from pathlib import Path

import pytest

from protonrun.core.executables import Executable
from protonrun.core.prefixes import PrefixMode, PrefixOwner, PrefixPaths, PrefixPolicy
from protonrun.core.settings import (
    ApplicationSettings,
    Backend,
    Environment,
    LaunchOptions,
    LaunchRequest,
    LaunchSettings,
    Profile,
    ProtonSelection,
)


def test_identity_follows_alias_but_keeps_selected_path(tmp_path: Path) -> None:
    real = tmp_path / "Späce 游戏.exe"
    real.touch()
    alias = tmp_path / "alias.exe"
    alias.symlink_to(real)
    selection = Executable.identify(Path("alias.exe"), base=tmp_path)
    assert selection == Executable.identify(real)
    assert selection.selected_path == alias
    assert selection.path == real
    assert not selection.missing

    renamed = real.rename(tmp_path / "renamed.exe")
    assert selection.missing
    assert Executable.identify(alias) == selection
    assert Executable.identify(renamed) != selection


def test_identity_resolves_dotdot_after_symlink(tmp_path: Path) -> None:
    folder = tmp_path / "outer" / "inner"
    folder.mkdir(parents=True)
    alias = tmp_path / "link"
    alias.symlink_to(folder)
    selected = Executable.identify(alias / ".." / "missing.exe")
    assert selected.path == folder.parent / "missing.exe"
    assert selected.selected_path == alias / ".." / "missing.exe"
    assert selected.missing


def test_identity_rejects_symbolic_link_loop(tmp_path: Path) -> None:
    loop = tmp_path / "loop"
    loop.symlink_to(loop)
    with pytest.raises(ValueError, match="symbolic links"):
        Executable.identify(loop)


def test_effective_settings_respect_presence_and_precedence(tmp_path: Path) -> None:
    exe = Executable.identify(tmp_path / "missing.exe")
    defaults = ApplicationSettings(
        LaunchSettings(
            proton=ProtonSelection("default-version"),
            arguments=("--default",),
            working_directory=tmp_path,
            environment=Environment((("TITLE", "default"),)),
        )
    )
    profile = Profile(
        exe,
        LaunchOptions(
            backend=Backend.DIRECT,
            proton=ProtonSelection("profile-version"),
            arguments=("--profile", "two words"),
            capture_logs=False,
        ),
    )
    request = LaunchRequest(
        exe,
        LaunchOptions(
            proton=ProtonSelection(),
            working_directory=None,
            environment=Environment(),
            arguments=(),
        ),
    )
    assert LaunchRequest(exe).effective(defaults, profile).arguments == ("--profile", "two words")
    result = request.effective(defaults, profile)
    assert result == LaunchSettings(backend=Backend.DIRECT, capture_logs=False)
    assert LaunchRequest(exe).effective(defaults) == defaults.defaults


def test_profile_identity_must_match_request(tmp_path: Path) -> None:
    request = LaunchRequest(Executable.identify(tmp_path / "first.exe"))
    profile = Profile(Executable.identify(tmp_path / "second.exe"))
    with pytest.raises(ValueError, match="different executable"):
        request.effective(ApplicationSettings(), profile)


@pytest.mark.parametrize("name", ["", "A=B", "9VAR", "SPACE VAR", "Å", "A\0B"])
def test_invalid_environment_names_do_not_leak_values(name: str) -> None:
    secret = "private-token-content"
    with pytest.raises(ValueError, match="variable name") as error:
        Environment(((name, secret),))
    assert secret not in str(error.value)


def test_environment_and_arguments_preserve_literal_values_and_redact_repr() -> None:
    env = Environment((("EMPTY", ""), ("TOKEN", "secret")))
    options = LaunchOptions(environment=env, arguments=("", "secret argument", "two words", ";"))
    assert dict(env.entries)["EMPTY"] == ""
    assert options.arguments == ("", "secret argument", "two words", ";")
    assert "secret" not in repr(options)
    with pytest.raises(ValueError, match="duplicate"):
        Environment((("A", "first"), ("A", "second")))
    with pytest.raises(ValueError, match="NUL"):
        Environment((("A", "secret\0"),))
    with pytest.raises(ValueError, match="NUL"):
        LaunchOptions(arguments=("secret\0",))


def test_prefix_policies_keep_wine_and_compatibility_paths_distinct(tmp_path: Path) -> None:
    root = tmp_path / "managed"
    exe = Executable.identify(tmp_path / "game.exe")
    assert PrefixPolicy().resolve(root, exe) == PrefixPaths(root / "shared", root / "shared/pfx")
    isolated = PrefixPolicy(PrefixMode.ISOLATED).resolve(root, exe)
    assert isolated.compatibility_root is not None
    assert isolated.compatibility_root.parent == root / "isolated"
    assert isolated.wine_prefix == isolated.compatibility_root / "pfx"
    assert isolated == PrefixPolicy(PrefixMode.ISOLATED).resolve(root, exe)
    custom = PrefixPaths(wine_prefix=tmp_path / "existing")
    assert (
        PrefixPolicy(PrefixMode.CUSTOM, PrefixOwner.EXTERNAL, custom).resolve(root, exe) == custom
    )
    assert not root.exists()
    assert not (tmp_path / "existing").exists()


@pytest.mark.parametrize(
    ("mode", "owner"),
    [(PrefixMode.CUSTOM, PrefixOwner.MANAGED), (PrefixMode.ISOLATED, PrefixOwner.EXTERNAL)],
)
def test_invalid_prefix_combinations_are_rejected(mode: PrefixMode, owner: PrefixOwner) -> None:
    with pytest.raises(ValueError, match="prefix|policies"):
        PrefixPolicy(mode, owner)


def test_existing_shared_prefix_can_be_selected_without_adoption(tmp_path: Path) -> None:
    root = tmp_path / "existing"
    wine = root / "pfx"
    wine.mkdir(parents=True)
    save = wine / "user-data"
    save.write_bytes(b"save")
    exe = Executable.identify(tmp_path / "game.exe")
    paths = PrefixPaths(root, wine)
    choice = PrefixPolicy(PrefixMode.SHARED, PrefixOwner.EXTERNAL, paths)
    assert choice.resolve(tmp_path / "managed", exe) == paths
    assert save.read_bytes() == b"save"
    assert not (tmp_path / "managed").exists()


@pytest.mark.parametrize("fallback", [False, True])
def test_executable_resolution_does_not_hide_permission_failure(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, fallback: bool
) -> None:
    candidate = tmp_path / "blocked.exe"
    permission = PermissionError("fixture denies access")
    original_lstat = Path.lstat

    def fake_resolve(path: Path, strict: bool = False) -> Path:
        assert path == candidate and strict
        if fallback:
            raise FileNotFoundError
        raise permission

    def fake_lstat(path: Path) -> object:
        if path == candidate:
            raise permission
        return original_lstat(path)

    monkeypatch.setattr(Path, "resolve", fake_resolve)
    monkeypatch.setattr(Path, "lstat", fake_lstat)
    with pytest.raises(PermissionError) as error:
        Executable.identify(candidate)
    assert error.value is permission


def test_fallback_normalizes_loop_discovered_after_strict_lookup(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    candidate = tmp_path / "changed.exe"
    candidate.symlink_to(candidate)

    def fake_resolve(path: Path, strict: bool = False) -> Path:
        assert path == candidate and strict
        raise FileNotFoundError

    monkeypatch.setattr(Path, "resolve", fake_resolve)
    with pytest.raises(ValueError, match="symbolic links"):
        Executable.identify(candidate)
