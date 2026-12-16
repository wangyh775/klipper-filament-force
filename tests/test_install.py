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


def test_example_cfg_does_not_set_oh_shit_force() -> None:
    # SAVE_CONFIG cannot override an option that lives in an include.
    for line in (ROOT / "filament_force.cfg").read_text(encoding="utf-8").splitlines():
        if line.split("#", 1)[0].strip().startswith("oh_shit_force"):
            raise AssertionError("oh_shit_force in the include fights SAVE_CONFIG")


def test_install_configs_overwrites_with_backups(tmp_path):
    dest = tmp_path / "config"
    dest.mkdir()
    names = ("filament_force.cfg", "filament_force_z_adjust.cfg",
             "filament_force_diagnostic.cfg", "filament_force_recording.cfg")
    for name in (*names, "printer.cfg", "filament_force_model.json"):
        (dest / name).write_text(name)
    _install.install_configs(ROOT, dest)
    _install.install_configs(ROOT, dest)
    backup, = dest.glob(".filament-force-backup-*")
    for name in names:
        assert (dest / name).read_bytes() == (ROOT / name).read_bytes()
        assert (backup / (name + ".bak")).read_text() == name
    for name in ("printer.cfg", "filament_force_model.json"):
        assert (dest / name).read_text() == name


def test_install_configs_stages_all_files_before_overwrite(tmp_path):
    dest = tmp_path / "config"
    dest.mkdir()
    base = dest / "filament_force.cfg"
    base.write_text("my calibration")
    for name in _install.CONFIG_FILES[:-1]:
        (tmp_path / name).write_text("replacement")
    with pytest.raises(FileNotFoundError):
        _install.install_configs(tmp_path, dest)
    assert base.read_text() == "my calibration"
    assert list(dest.iterdir()) == [base]


def test_install_configs_can_retry_an_interrupted_write(tmp_path, monkeypatch) -> None:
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
            _install.install_configs(ROOT, dest.parent)

    assert list(dest.parent.iterdir()) == []
    _install.install_configs(ROOT, dest.parent)
    assert dest.read_bytes() == (ROOT / dest.name).read_bytes()


def test_install_configs_preserves_a_config_created_during_staging(tmp_path, monkeypatch) -> None:
    dest = tmp_path / "config" / "filament_force.cfg"
    write_bytes = Path.write_bytes

    def create_competing_config(path, contents):
        written = write_bytes(path, contents)
        if path.name == dest.name:
            dest.write_text("printer config")
        return written

    monkeypatch.setattr(Path, "write_bytes", create_competing_config)
    with pytest.raises(RuntimeError, match="changed during install"):
        _install.install_configs(ROOT, dest.parent)
    assert dest.read_bytes() == b"printer config"
    assert list(dest.parent.iterdir()) == [dest]


def test_cli_copies_to_selected_config_dir_without_prompting(tmp_path, monkeypatch) -> None:
    monkeypatch.setattr(sys, "argv", ["install.py", str(tmp_path), "--config-dir",
                                      str(tmp_path / "config")])
    monkeypatch.setattr(_install, "install", lambda *_: None)
    monkeypatch.setattr(_install, "prompt_restart_klipper", lambda: None)
    _install.main()
    for name in _install.CONFIG_FILES:
        assert (tmp_path / "config" / name).read_bytes() == (ROOT / name).read_bytes()


def test_optional_moonraker_component_install(tmp_path: Path) -> None:
    components = tmp_path / "moonraker" / "components"
    components.mkdir(parents=True)
    (components / "klippy_apis.py").touch()
    link = _install.install_moonraker(tmp_path, ROOT)
    assert link.is_symlink()
    assert link.resolve() == ROOT / "src" / "filament_force_events.py"
    assert _install.install_moonraker(tmp_path, ROOT) == link
