"""Development-facing argument parsing and backend orchestration."""

import os
import signal
import sys
from argparse import REMAINDER, ArgumentParser, Namespace
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from threading import Event

import protonrun.cli.graphics as graphics
from protonrun.core.commands import Command
from protonrun.core.executables import Executable
from protonrun.core.installations import Installation
from protonrun.core.prefixes import PrefixMode, PrefixOwner, PrefixPaths, PrefixPolicy
from protonrun.core.settings import (
    UNSET,
    Backend,
    Environment,
    LaunchOptions,
    LaunchRequest,
    LaunchSettings,
    ProtonSelection,
)
from protonrun.graphics.resolver import GraphicsPlan
from protonrun.launch import diagnostics, direct, umu
from protonrun.launch.process import execute
from protonrun.launch.protocol import Result
from protonrun.prefixes.inspection import Inspection, inspect
from protonrun.prefixes.records import read_record
from protonrun.prefixes.session import Authorization, PrefixUse, acquire, preview
from protonrun.proton.discovery import discover, select, validate_installation
from protonrun.proton.locations import search_roots, steam_roots
from protonrun.storage.configuration import Configuration
from protonrun.storage.locations import Locations
from protonrun.storage.profiles import Profiles
from protonrun.storage.recent import Recent


def add_launch_parser(parser: ArgumentParser) -> None:
    parser.add_argument("--backend", choices=tuple(Backend))
    parser.add_argument("--proton", help="Installed Proton version or absolute installation path")
    parser.add_argument("--search-root", action="append", default=[], type=Path)
    parser.add_argument("--steam-client", type=Path)
    parser.add_argument("--cwd", type=Path)
    parser.add_argument("--env", action="append", metavar="NAME=VALUE")
    parser.add_argument(
        "--monitor-gpu", help="MangoHud GPU model or label from the hardware report"
    )
    parser.add_argument(
        "--umu-drm-log", type=Path, help="Check UMU PCI visibility with a raw MangoHud debug log"
    )
    parser.add_argument("--graphics", action="append", default=[], metavar="OPTION=VALUE")
    parser.add_argument(
        "--raw-log", action="store_true", help="Capture output that may contain secrets"
    )
    prefix = parser.add_mutually_exclusive_group()
    prefix.add_argument("--isolated", action="store_true")
    prefix.add_argument("--compat-root", type=Path)
    parser.add_argument("--wine-prefix", type=Path)
    parser.add_argument("--managed-prefix", action="store_true")
    authorization = parser.add_mutually_exclusive_group()
    authorization.add_argument("--inspect", action="store_true")
    authorization.add_argument(
        "--plan", action="store_true", help="Inspect graphics and launch plan"
    )
    authorization.add_argument("--approve-prefix", metavar="TOKEN")
    authorization.add_argument("--adopt-prefix", metavar="TOKEN")
    parser.add_argument("executable", type=Path)
    parser.add_argument("arguments", nargs=REMAINDER)


def prefix_override(args: Namespace) -> PrefixPolicy | None:
    if args.isolated:
        if args.wine_prefix is not None or args.managed_prefix:
            raise ValueError("Isolated prefixes use ProtonRun's derived locations")
        return PrefixPolicy(PrefixMode.ISOLATED)
    if args.compat_root is None and args.wine_prefix is None:
        if args.managed_prefix:
            raise ValueError("--managed-prefix requires an explicit custom prefix path")
        return None
    owner = PrefixOwner.MANAGED if args.managed_prefix else PrefixOwner.EXTERNAL
    paths = PrefixPaths(absolute(args.compat_root), absolute(args.wine_prefix))
    return PrefixPolicy(PrefixMode.CUSTOM, owner, paths)


def absolute(path: Path | None) -> Path | None:
    return None if path is None else Path.cwd() / path


def environment_override(entries: list[str] | None) -> Environment | None:
    if entries is None:
        return None
    items = []
    for entry in entries:
        name, separator, value = entry.partition("=")
        if not separator:
            raise ValueError("--env expects NAME=VALUE")
        items.append((name, value))
    return Environment(tuple(items))


def request_for(args: Namespace) -> LaunchRequest:
    values: list[str] = args.arguments
    forwarded = values[1:] if values[:1] == ["--"] else values
    return LaunchRequest(
        Executable.identify(args.executable),
        LaunchOptions(
            backend=Backend(args.backend) if args.backend else None,
            proton=ProtonSelection(args.proton) if args.proton is not None else None,
            prefix=prefix_override(args),
            arguments=tuple(forwarded) if values else None,
            working_directory=args.cwd.resolve(strict=True) if args.cwd is not None else UNSET,
            environment=environment_override(args.env),
            graphics=graphics.overrides(args.graphics),
        ),
    )


def installation_for(
    args: Namespace, locations: Locations, settings: LaunchSettings
) -> Installation:
    selected = settings.proton
    if selected.version is not None and Path(selected.version).is_absolute():
        try:
            explicit = validate_installation(Path(selected.version))
        except (OSError, ValueError, RuntimeError) as error:
            raise ValueError(
                f"Selected Proton installation is unavailable or invalid: {error}"
            ) from None
        return select((explicit,), ProtonSelection(explicit.identity), settings.backend)
    roots = search_roots(
        managed=locations.proton,
        xdg_data=locations.data.parent,
        home=Path.home(),
        configured=(Path(os.path.abspath(path)) for path in args.search_root),
    )
    return select(discover(roots), selected, settings.backend)


def client_for(args: Namespace, locations: Locations) -> Path | None:
    if args.steam_client is not None:
        return absolute(args.steam_client)
    return next(
        (
            path
            for path in steam_roots(Path.home(), locations.data.parent)
            if direct.client_available(path)
        ),
        None,
    )


@contextmanager
def cancellation() -> Iterator[Event]:
    cancel = Event()
    previous = {}
    try:
        for sig in (signal.SIGINT, signal.SIGTERM):
            previous[sig] = signal.signal(sig, lambda _sig, _frame: cancel.set())
        yield cancel
    finally:
        for sig, handler in previous.items():
            signal.signal(sig, handler)


def show_inspection(
    use: PrefixUse,
    observed: Inspection,
    token: str | None,
    adoption: str | None,
) -> None:
    record = read_record(use.state, observed)
    ownership = "unverified" if record is None else record.evidence(observed).owner.value
    print(f"Prefix layout: {observed.layout.value}; ownership: {ownership}")
    print(f"Compatibility root: {observed.paths.compatibility_root}")
    print(f"Wine prefix: {observed.paths.wine_prefix}")
    if token is not None:
        print("Proton or UMU can modify this prefix. An approved external launch creates a backup.")
        print(f"Approve use: --approve-prefix {token}")
        if adoption is not None:
            print(f"Approve adoption and launch: --adopt-prefix {adoption}")


def outcome_code(result: Result) -> int:
    if result.cancelled:
        return 130
    if result.failure or result.code is None:
        print(f"protonrun: {result.failure or 'Backend did not start'}", file=sys.stderr)
        return 1
    if result.code != 0:
        print(
            "protonrun: backend exited unsuccessfully; verify the runtime or enable --raw-log for details",
            file=sys.stderr,
        )
    return result.code if result.code >= 0 else 128 - result.code


def launch(args: Namespace) -> int:
    if sys.platform != "linux" or os.uname().machine != "x86_64":
        raise ValueError("Development launch currently requires x86_64 Linux")
    locations = Locations.resolve()
    request = request_for(args)
    executable = request.executable
    if executable.missing or executable.path.suffix.lower() != ".exe":
        raise ValueError("Select an existing regular Windows .exe file")
    config = Configuration(locations.settings).load()
    settings = request.effective(config, Profiles(locations.profiles).load(executable))
    args.search_root = [*args.search_root, *config.proton_search_paths]
    installation = installation_for(args, locations, settings)
    paths = settings.prefix.resolve(locations.prefixes, executable)
    use = PrefixUse(
        paths,
        settings.prefix.owner,
        installation,
        settings.backend,
        locations.prefixes,
        locations.state / "prefix-records",
    )
    observed, token, adoption = preview(use)
    validate_storage_separation(observed, locations)
    if args.inspect:
        show_inspection(use, observed, token, adoption)
        return 0
    return run_selected(args, locations, request, settings, use, observed)


def validate_storage_separation(observed: Inspection, locations: Locations) -> None:
    root = observed.paths.compatibility_root
    assert root is not None
    for directory in (locations.config.resolve(), locations.state.resolve()):
        if root.is_relative_to(directory) or directory.is_relative_to(root):
            raise ValueError("Prefix location overlaps ProtonRun's settings or state directory")


def run_selected(
    args: Namespace,
    locations: Locations,
    request: LaunchRequest,
    settings: LaunchSettings,
    use: PrefixUse,
    observed: Inspection,
) -> int:
    if args.raw_log and not settings.capture_logs:
        raise ValueError("Raw capture requires launch logging to be enabled")
    prepared = prepare_command(args, locations, request, settings, use, observed)
    if prepared is None:
        return 0
    command, contribution = prepared
    installation = use.installation
    if args.raw_log:
        print(
            "protonrun: raw output may contain secrets; review it before sharing", file=sys.stderr
        )
    token = args.approve_prefix or args.adopt_prefix
    approved = (
        Authorization(token, adopt=args.adopt_prefix is not None) if token is not None else None
    )
    with cancellation() as cancel, acquire(use, observed, approved) as lease:
        if validate_installation(installation.root) != installation:
            lease.finished()
            raise ValueError("Selected Proton installation changed during launch preparation")
        if inspect(use.requested) != lease.prepared:
            raise ValueError("Prefix changed during launch preparation")
        try:
            graphics.recheck_monitoring(contribution)
        except ValueError:
            lease.finished()
            raise
        result = execute(command, lease.descriptors, cancel, raw=args.raw_log)
        lease.finished()
    record_outcome(locations, request, settings, use, observed, command.directory, result)
    return outcome_code(result)


def prepare_command(
    args: Namespace,
    locations: Locations,
    request: LaunchRequest,
    settings: LaunchSettings,
    use: PrefixUse,
    observed: Inspection,
) -> tuple[Command, GraphicsPlan] | None:
    installation = use.installation
    host = graphics.observe_for_launch(
        settings, report_host=args.plan, named_monitor=args.monitor_gpu is not None
    )
    if args.monitor_gpu is not None:
        if {"mangohud_gpu_mode", "mangohud_gpu"} & {
            item.partition("=")[0] for item in args.graphics
        }:
            raise ValueError("--monitor-gpu conflicts with a launch-level MangoHud GPU override")
        settings = graphics.select_monitor(settings, host, args.monitor_gpu)
    if args.umu_drm_log is not None:
        host = graphics.with_umu_evidence(host, settings, args.umu_drm_log)
    contribution = graphics.plan(os.environ, installation, settings, host)
    command = graphics.wrap(
        backend_plan(args, locations, request, settings, use, observed, contribution.environment),
        contribution,
    )
    if not command.directory.is_dir():
        raise ValueError("The launch working directory does not exist")
    if args.plan:
        assert host is not None
        graphics.show_plan(host, installation, settings, command, contribution, observed.paths)
        return None
    graphics.show_warnings(contribution)
    return command, contribution


def backend_plan(
    args: Namespace,
    locations: Locations,
    request: LaunchRequest,
    settings: LaunchSettings,
    use: PrefixUse,
    observed: Inspection,
    contribution: Environment,
) -> Command:
    if settings.backend == Backend.UMU:
        return umu.plan(
            request.executable,
            settings,
            use.installation,
            observed.paths,
            os.environ,
            graphics=contribution,
        )
    return direct.plan(
        request.executable,
        settings,
        use.installation,
        observed.paths,
        os.environ,
        client_for(args, locations),
        graphics=contribution,
    )


def record_outcome(
    locations: Locations,
    request: LaunchRequest,
    settings: LaunchSettings,
    use: PrefixUse,
    observed: Inspection,
    directory: Path,
    result: Result,
) -> None:
    if settings.capture_logs:
        fields: dict[str, object] = {
            "executable": str(request.executable.path),
            "backend": settings.backend.value,
            "proton": use.installation.identity,
            "version": use.installation.version,
            "compatibility_root": str(observed.paths.compatibility_root),
            "wine_prefix": str(observed.paths.wine_prefix),
            "working_directory": str(directory),
        }
        try:
            diagnostics.save(locations.logs, fields, result)
        except (OSError, ValueError):
            print("protonrun: could not write launch diagnostics", file=sys.stderr)
    if result.successful:
        try:
            Recent(locations.recent).record_success(request.executable)
        except (OSError, ValueError):
            print("protonrun: could not update recent applications", file=sys.stderr)
