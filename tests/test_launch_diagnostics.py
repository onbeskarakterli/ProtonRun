from pathlib import Path

from protonrun.launch.diagnostics import KEEP_LAUNCHES, save
from protonrun.launch.protocol import Result


def test_launch_retention_removes_old_owned_pairs_only(tmp_path: Path) -> None:
    root = tmp_path / "logs"
    root.mkdir()
    user_file = root / "notes.json"
    user_file.write_text("unrelated")
    first = save(root, {"executable": "/game.exe"}, Result(True, 0, raw=b"private raw"))
    for _ in range(KEEP_LAUNCHES):
        save(root, {"executable": "/game.exe"}, Result(True, 0))
    assert not first.exists() and not first.with_suffix(".raw").exists()
    assert user_file.read_text() == "unrelated"
    assert len(list(root.glob("*.json"))) == KEEP_LAUNCHES + 1
