from pathlib import Path
from typing import cast

from protonrun.core.executables import Executable
from protonrun.core.prefixes import (
    ObservedPrefixOwner,
    PrefixAdoptionAuthorization,
    PrefixMode,
    PrefixPaths,
    PrefixPolicy,
    VerifiedPrefixOwnership,
)
from protonrun.core.settings import ApplicationSettings, LaunchSettings
from protonrun.storage.configuration import Configuration


def test_serialized_managed_request_cannot_supply_verified_ownership(tmp_path: Path) -> None:
    external = tmp_path / "existing"
    external.mkdir()
    data = external / "save"
    data.write_bytes(b"save")
    paths = PrefixPaths(external, external / "pfx")
    config = Configuration(tmp_path / "settings.json")
    config.save(
        ApplicationSettings(LaunchSettings(prefix=PrefixPolicy(PrefixMode.CUSTOM, paths=paths)))
    )
    requested = config.load().defaults.prefix
    resolved = requested.resolve(tmp_path / "managed", Executable.identify(tmp_path / "game.exe"))
    assert resolved == paths
    requested_as_evidence = VerifiedPrefixOwnership(
        resolved, cast(ObservedPrefixOwner, requested.owner)
    )
    assert not requested_as_evidence.covers_managed(resolved)
    assert data.read_bytes() == b"save"


def test_verified_management_and_adoption_are_separate_and_path_bound(tmp_path: Path) -> None:
    paths = PrefixPaths(tmp_path / "prefix")
    others = PrefixPaths(tmp_path / "other")
    external = VerifiedPrefixOwnership(paths, ObservedPrefixOwner.EXTERNAL)
    managed = VerifiedPrefixOwnership(paths, ObservedPrefixOwner.MANAGED)
    approval = PrefixAdoptionAuthorization(paths)
    assert not external.covers_managed(paths)
    assert approval.covers(paths)
    assert not approval.covers(others)
    assert managed.covers_managed(paths)
    assert not managed.covers_managed(others)
    assert not PrefixAdoptionAuthorization(PrefixPaths()).covers(PrefixPaths())
    assert not VerifiedPrefixOwnership(PrefixPaths(), ObservedPrefixOwner.MANAGED).covers_managed(
        PrefixPaths()
    )
