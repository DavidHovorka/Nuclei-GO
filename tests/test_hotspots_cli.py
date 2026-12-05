import builtins
import runpy
import sys
from pathlib import Path

import pytest

from hotspots import cli
from hotspots.config import ConfigError
from hotspots.dataset import DatasetError


def _stub_pipeline(monkeypatch: pytest.MonkeyPatch) -> list[list[str] | None]:
    recorded: list[list[str] | None] = []
    sentinel = object()
    monkeypatch.setattr(cli, "load_config", lambda _path: sentinel)
    monkeypatch.setattr(cli, "run", lambda _cfg, steps=None: recorded.append(steps))
    return recorded


def test_steps_default_passes_none(monkeypatch):
    recorded = _stub_pipeline(monkeypatch)
    assert cli.main([]) == 0
    assert recorded == [None]


def test_steps_repeated_flags_are_combined(monkeypatch):
    recorded = _stub_pipeline(monkeypatch)
    assert cli.main(["--steps", "maps", "--steps", "isolines"]) == 0
    assert recorded == [["maps", "isolines"]]


def test_steps_duplicates_and_out_of_order_run_once_in_pipeline_order(monkeypatch):
    # Only the step functions are replaced, so the real pipeline.run decides the order.
    from hotspots import pipeline

    ran: list[str] = []
    for name in pipeline.STEPS:
        monkeypatch.setitem(pipeline.STEPS, name, lambda _ctx, name=name: ran.append(name))
    monkeypatch.setattr(cli, "load_config", lambda _path: object())
    assert cli.main(["--steps", "export", "maps", "--steps", "overview", "maps", "--steps", "export"]) == 0
    assert ran == ["overview", "maps", "export"]


def test_keyboard_interrupt_in_main_returns_130_without_path_leak(monkeypatch, capsys):
    def _interrupt(_cfg, _steps=None):
        raise KeyboardInterrupt("/secret/user/path/data.csv")

    monkeypatch.setattr(cli, "load_config", lambda _path: object())
    monkeypatch.setattr(cli, "run", _interrupt)

    assert cli.main([]) == 130
    captured = capsys.readouterr()
    assert captured.err == "error: interrupted\n"
    assert "/secret/" not in captured.err
    assert "Traceback" not in captured.err
    assert str(Path(cli.__file__).parent) not in captured.err


def test_keyboard_interrupt_in_load_config_returns_130(monkeypatch, capsys):
    def _interrupt(_path):
        raise KeyboardInterrupt

    monkeypatch.setattr(cli, "load_config", _interrupt)
    assert cli.main([]) == 130
    assert capsys.readouterr().err == "error: interrupted\n"


def test_keyboard_interrupt_with_debug_reraises(monkeypatch):
    monkeypatch.setattr(cli, "load_config", lambda _path: object())

    def _interrupt(_cfg, _steps=None):
        raise KeyboardInterrupt

    monkeypatch.setattr(cli, "run", _interrupt)
    with pytest.raises(KeyboardInterrupt):
        cli.main(["--debug"])


def test_main_module_catches_keyboard_interrupt_during_import(monkeypatch, capsys):
    monkeypatch.setattr(sys, "argv", ["hotspots"])
    monkeypatch.delitem(sys.modules, "hotspots.cli", raising=False)
    real_import = builtins.__import__

    def _interrupt_cli_import(name, globals=None, locals=None, fromlist=(), level=0):
        if name == "cli" and level == 1 and globals and globals.get("__package__") == "hotspots":
            raise KeyboardInterrupt
        return real_import(name, globals, locals, fromlist, level)

    monkeypatch.setattr(builtins, "__import__", _interrupt_cli_import)

    with pytest.raises(SystemExit) as exc_info:
        runpy.run_module("hotspots", run_name="__main__")

    assert exc_info.value.code == 130
    err = capsys.readouterr().err
    assert err == "error: interrupted\n"
    assert "Traceback" not in err
    assert str(Path(cli.__file__).parent) not in err


def test_main_module_catches_keyboard_interrupt_during_main(monkeypatch, capsys):
    monkeypatch.setattr(sys, "argv", ["hotspots"])

    def _interrupt(_argv=None):
        raise KeyboardInterrupt

    monkeypatch.setattr(cli, "main", _interrupt)

    with pytest.raises(SystemExit) as exc_info:
        runpy.run_module("hotspots", run_name="__main__")

    assert exc_info.value.code == 130
    err = capsys.readouterr().err
    assert err == "error: interrupted\n"
    assert "Traceback" not in err


def test_main_module_reraises_keyboard_interrupt_with_debug(monkeypatch):
    monkeypatch.setattr(sys, "argv", ["hotspots", "--debug"])

    def _interrupt(_argv=None):
        raise KeyboardInterrupt

    monkeypatch.setattr(cli, "main", _interrupt)

    with pytest.raises(KeyboardInterrupt):
        runpy.run_module("hotspots", run_name="__main__")


@pytest.mark.parametrize(
    ("exc_type", "message"),
    [
        (ConfigError, "invalid config key"),
        (DatasetError, "missing required column"),
    ],
)
def test_config_and_dataset_errors_without_debug_return_2(monkeypatch, capsys, exc_type, message):
    def _fail(_path):
        raise exc_type(message)

    monkeypatch.setattr(cli, "load_config", _fail)
    assert cli.main([]) == 2
    err = capsys.readouterr().err
    assert err == f"error: {message}\n"
    assert "Traceback" not in err


@pytest.mark.parametrize(
    ("exc_type", "message"),
    [
        (ConfigError, "invalid config key"),
        (DatasetError, "missing required column"),
    ],
)
def test_config_and_dataset_errors_with_debug_reraise_with_cause(monkeypatch, exc_type, message):
    cause = ValueError("underlying root cause")

    def _fail(_path):
        raise exc_type(message) from cause

    monkeypatch.setattr(cli, "load_config", _fail)
    with pytest.raises(exc_type, match=message) as exc_info:
        cli.main(["--debug"])
    assert exc_info.value.__cause__ is cause
