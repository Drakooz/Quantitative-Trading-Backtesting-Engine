"""Regression tests for the standalone launcher's config and child commands."""
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
import gui_launcher


def test_source_config_is_project_file(monkeypatch):
    monkeypatch.delattr(sys, "frozen", raising=False)
    assert gui_launcher.initialize_config() == Path(__file__).resolve().parents[1] / "config.yaml"


def test_bundle_config_is_written_once(monkeypatch, tmp_path):
    bundle = tmp_path / "unpacked"
    bundle.mkdir()
    bundled_config = bundle / "config.yaml"
    bundled_config.write_text("default: true")
    local = tmp_path / "Local"
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    monkeypatch.setattr(sys, "_MEIPASS", str(bundle), raising=False)
    monkeypatch.setenv("LOCALAPPDATA", str(local))
    config = gui_launcher.initialize_config()
    assert config == local / "QuantBacktestEngine" / "config.yaml"
    assert config.read_text() == "default: true"
    config.write_text("edited: true")
    assert gui_launcher.initialize_config().read_text() == "edited: true"
    assert bundled_config.read_text() == "default: true"


def test_frozen_child_dispatch_uses_exe_not_python_module_option(monkeypatch):
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    for mode in ("--backtest-child", "--dashboard-child"):
        assert gui_launcher.child_command(mode, ["--help"]) == [sys.executable, mode, "--help"]
