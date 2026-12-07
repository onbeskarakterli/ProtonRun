"""Validation and serialization for typed settings and executable records."""

from pathlib import Path

from protonrun.core.executables import Executable
from protonrun.core.graphics import GraphicsSettings
from protonrun.core.prefixes import PrefixMode, PrefixOwner, PrefixPaths, PrefixPolicy
from protonrun.core.settings import (
    UNSET,
    ApplicationSettings,
    Backend,
    Environment,
    LaunchOptions,
    ProtonSelection,
    Unset,
    apply_options,
)
from protonrun.storage.json_store import Document, StorageError, check_fields, object_value

LAUNCH_FIELDS = {
    "backend",
    "proton_version",
    "prefix",
    "arguments",
    "working_directory",
    "environment",
    "capture_logs",
    "graphics",
}


def text(value: object, field: str) -> str:
    if not isinstance(value, str) or "\0" in value:
        raise StorageError(f"{field} must be a string without NUL characters")
    try:
        value.encode("utf-8")
    except UnicodeEncodeError:
        raise StorageError(f"{field} contains invalid Unicode") from None
    return value


def path_value(value: object, field: str) -> Path:
    return Path(text(value, field))


def optional_path(value: object, field: str) -> Path | None:
    return None if value is None else path_value(value, field)


def optional_text(value: object, field: str) -> str | None:
    return None if value is None else text(value, field)


def backend(value: object) -> Backend:
    try:
        return Backend(text(value, "backend"))
    except ValueError:
        raise StorageError("Invalid launch backend") from None


def prefix(value: object) -> PrefixPolicy:
    body = object_value(value, "prefix")
    check_fields(body, {"mode", "owner", "compatibility_root", "wine_prefix"}, "prefix")
    try:
        mode = PrefixMode(text(body.get("mode"), "prefix mode"))
        owner = PrefixOwner(text(body.get("owner"), "prefix owner"))
    except ValueError:
        raise StorageError("Invalid prefix mode or owner") from None
    return PrefixPolicy(
        mode,
        owner,
        PrefixPaths(
            optional_path(body.get("compatibility_root"), "compatibility_root"),
            optional_path(body.get("wine_prefix"), "wine_prefix"),
        ),
    )


def dump_prefix(policy: PrefixPolicy) -> Document:
    result: Document = {"mode": policy.mode.value, "owner": policy.owner.value}
    paths = policy.paths
    if paths.compatibility_root is not None:
        result["compatibility_root"] = str(paths.compatibility_root)
    if paths.wine_prefix is not None:
        result["wine_prefix"] = str(paths.wine_prefix)
    return result


def arguments(value: object) -> tuple[str, ...]:
    if not isinstance(value, list):
        raise StorageError("arguments must be a list of strings")
    return tuple(text(item, "launch argument") for item in value)


def environment(value: object) -> Environment:
    entries = object_value(value, "environment")
    return Environment(
        tuple((key, text(item, "environment value")) for key, item in entries.items())
    )


def boolean(value: object) -> bool:
    if not isinstance(value, bool):
        raise StorageError("capture_logs must be a boolean")
    return value


def load_options(value: object) -> LaunchOptions:
    body = object_value(value, "launch options")
    check_fields(body, LAUNCH_FIELDS, "Launch options")
    return LaunchOptions(
        backend=backend(body["backend"]) if "backend" in body else None,
        proton=(
            ProtonSelection(optional_text(body["proton_version"], "proton_version"))
            if "proton_version" in body
            else None
        ),
        prefix=prefix(body["prefix"]) if "prefix" in body else None,
        arguments=arguments(body["arguments"]) if "arguments" in body else None,
        working_directory=(
            optional_path(body["working_directory"], "working_directory")
            if "working_directory" in body
            else UNSET
        ),
        environment=environment(body["environment"]) if "environment" in body else None,
        capture_logs=boolean(body["capture_logs"]) if "capture_logs" in body else None,
        graphics=load_graphics(body.get("graphics", {})),
    )


def dump_options(options: LaunchOptions) -> Document:
    data: Document = {}
    if options.backend is not None:
        data["backend"] = options.backend.value
    if options.proton is not None:
        data["proton_version"] = options.proton.version
    if options.prefix is not None:
        data["prefix"] = dump_prefix(options.prefix)
    if options.arguments is not None:
        data["arguments"] = list(options.arguments)
    if not isinstance(options.working_directory, Unset):
        data["working_directory"] = path_string(options.working_directory)
    if options.environment is not None:
        data["environment"] = dict(options.environment.entries)
    if options.capture_logs is not None:
        data["capture_logs"] = options.capture_logs
    if options.graphics.entries:
        data["graphics"] = dict(options.graphics.entries)
    return data


def path_string(path: Path | None) -> str | None:
    return None if path is None else str(path)


def load_settings(body: Document) -> ApplicationSettings:
    check_fields(body, {"defaults", "proton_search_paths"}, "Settings")
    options = load_options(body.get("defaults", {}))
    search = body.get("proton_search_paths", [])
    if not isinstance(search, list):
        raise StorageError("proton_search_paths must be a list of absolute paths")
    return ApplicationSettings(
        apply_options(ApplicationSettings().defaults, options),
        tuple(path_value(path, "Proton search path") for path in search),
    )


def dump_settings(settings: ApplicationSettings) -> Document:
    defaults = settings.defaults
    result: Document = {
        "defaults": dump_options(
            LaunchOptions(
                backend=defaults.backend,
                proton=defaults.proton,
                prefix=defaults.prefix,
                arguments=defaults.arguments,
                working_directory=defaults.working_directory,
                environment=defaults.environment,
                capture_logs=defaults.capture_logs,
                graphics=defaults.graphics,
            )
        ),
    }
    if settings.proton_search_paths:
        result["proton_search_paths"] = [str(path) for path in settings.proton_search_paths]
    return result


def load_executable(value: object) -> Executable:
    body = object_value(value, "executable")
    check_fields(body, {"path", "selected_path"}, "Executable")
    return Executable(
        path_value(body.get("path"), "executable path"),
        path_value(body.get("selected_path"), "selected path"),
    )


def dump_executable(executable: Executable) -> Document:
    return {"path": str(executable.path), "selected_path": str(executable.selected_path)}


def load_graphics(value: object) -> GraphicsSettings:
    body = object_value(value, "graphics")
    try:
        return GraphicsSettings(
            tuple((key, text(item, "graphics option")) for key, item in body.items())
        )
    except ValueError as error:
        raise StorageError(str(error)) from None
