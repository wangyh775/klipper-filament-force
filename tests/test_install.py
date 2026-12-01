import importlib.util
from pathlib import Path
import sys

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
