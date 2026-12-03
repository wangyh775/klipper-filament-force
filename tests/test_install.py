import importlib.util
from contextlib import contextmanager
from pathlib import Path
import sys
from types import SimpleNamespace

import pytest

ROOT = Path(__file__).resolve().parents[1]
_spec = importlib.util.spec_from_file_location("ff_install", ROOT / "install.py")
assert _spec is not None and _spec.loader is not None
_install = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(_install)
copy_example_cfg = _install.copy_example_cfg


def test_copy_example_cfg_writes_missing_dest(tmp_path: Path) -> None:
    src = tmp_path / "filament_force.cfg"
    src.write_text("ok\n")
    dest = tmp_path / "config" / "filament_force.cfg"
    assert copy_example_cfg(src, dest) is True
    assert dest.read_text() == "ok\n"


def test_example_cfg_does_not_set_oh_shit_force() -> None:
    # SAVE_CONFIG cannot override an option that lives in an include.
    for line in (ROOT / "filament_force.cfg").read_text(encoding="utf-8").splitlines():
        if line.split("#", 1)[0].strip().startswith("oh_shit_force"):
            raise AssertionError("oh_shit_force in the include fights SAVE_CONFIG")


def test_copy_example_cfg_does_not_overwrite(tmp_path: Path) -> None:
    src = tmp_path / "filament_force.cfg"
    src.write_text("new\n")
    dest = tmp_path / "filament_force.cfg.dest"
    dest.write_text("mine\n")
    assert copy_example_cfg(src, dest) is False
    assert dest.read_text() == "mine\n"


def test_copy_example_cfg_can_retry_an_interrupted_write(tmp_path, monkeypatch) -> None:
    src = tmp_path / "filament_force.cfg"
    src.write_bytes(b"[filament_force]\n")
    dest = tmp_path / "config" / "filament_force.cfg"
    open_path = Path.open

    @contextmanager
    def fail_write(path, mode="r", *args, **kwargs):
        with open_path(path, mode, *args, **kwargs) as handle:
            if mode not in {"wb", "xb"}:
                yield handle
                return

            def partial_write(contents):
                handle.write(contents[:3])
                raise OSError("disk full")

            yield SimpleNamespace(write=partial_write)

    with monkeypatch.context() as patch:
        patch.setattr(Path, "open", fail_write)
        with pytest.raises(OSError, match="disk full"):
            copy_example_cfg(src, dest)

    assert list(dest.parent.iterdir()) == []
    assert copy_example_cfg(src, dest) is True
    assert dest.read_bytes() == src.read_bytes()


def test_copy_example_cfg_preserves_a_config_created_during_staging(tmp_path, monkeypatch) -> None:
    src = tmp_path / "example.cfg"
    src.write_bytes(b"example")
    dest = tmp_path / "config" / "filament_force.cfg"
    write_bytes = Path.write_bytes

    def create_competing_config(path, contents):
        written = write_bytes(path, contents)
        with dest.open("xb") as competing:
            competing.write(b"printer config")
        return written

    monkeypatch.setattr(Path, "write_bytes", create_competing_config)
    assert copy_example_cfg(src, dest) is False
    assert dest.read_bytes() == b"printer config"
    assert list(dest.parent.iterdir()) == [dest]


def test_cli_copies_to_selected_config_dir_without_prompting(tmp_path, monkeypatch) -> None:
    monkeypatch.setattr(sys, "argv", ["install.py", str(tmp_path), "--config-dir",
                                      str(tmp_path / "config")])
    monkeypatch.setattr(_install, "install", lambda *_: None)
    monkeypatch.setattr(_install, "prompt_restart_klipper", lambda: None)
    _install.main()
    assert (tmp_path / "config" / "filament_force.cfg").read_bytes() == (
        ROOT / "filament_force.cfg").read_bytes()


def test_optional_moonraker_component_install(tmp_path: Path) -> None:
    components = tmp_path / "moonraker" / "components"
    components.mkdir(parents=True)
    (components / "klippy_apis.py").touch()
    link = _install.install_moonraker(tmp_path, ROOT)
    assert link.is_symlink()
    assert link.resolve() == ROOT / "src" / "filament_force_events.py"
    assert _install.install_moonraker(tmp_path, ROOT) == link
