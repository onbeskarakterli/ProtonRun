import sys
from pathlib import Path

import pytest


@pytest.fixture
def proton_tree(tmp_path: Path) -> Path:
    root = tmp_path / "synthetic Proton"
    (root / "files/bin").mkdir(parents=True)
    (root / "files/share/default_pfx").mkdir(parents=True)
    (root / "files/share/default_pfx/system.reg").touch()
    for name in ("wine", "wine64", "wineserver"):
        path = root / "files/bin" / name
        path.touch()
        path.chmod(0o700)
    (root / "version").write_text("1760000000 GE-Proton11-17\n")
    (root / "toolmanifest.vdf").write_text(
        '"manifest" { "commandline" "/proton %verb%" "require_tool_appid" "4183110" }'
    )
    proton = root / "proton"
    proton.write_text(
        f"#!{sys.executable}\n"
        'CURRENT_PREFIX_VERSION="11.0-100"\n'
        "# STEAM_COMPAT_DATA_PATH STEAM_COMPAT_CLIENT_INSTALL_PATH waitforexitandrun\n"
    )
    proton.chmod(0o700)
    return root
