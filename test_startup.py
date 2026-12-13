"""Проверки конфигурации, запуска и завершения эмулятора."""

import json
from tarfile import TarFile
from tkinter import TclError
from unittest.mock import Mock

import pytest

from application import Application
from main import load_config, main
from terminal import Terminal


@pytest.fixture
def config(tmp_path):
    folder = tmp_path / "config folder"
    folder.mkdir()
    archive = folder / "vfs.tar"
    with TarFile.open(archive, "w"):
        pass
    path = folder / "config.json"
    path.write_text(json.dumps({"username": "user", "filesystem_path": "vfs.tar"}),
                    encoding="utf-8")
    return path, archive


def test_relative_archive_path(config, tmp_path, monkeypatch):
    path, archive = config
    monkeypatch.chdir(tmp_path)
    assert load_config(path) == ("user", archive)


def test_absolute_archive_path(config):
    path, archive = config
    path.write_text(json.dumps({"username": "Даниил", "filesystem_path": str(archive)}),
                    encoding="utf-8")
    assert load_config(path) == ("Даниил", archive)


@pytest.mark.parametrize("data", [None, [], {}, {"username": "", "filesystem_path": "vfs.tar"},
                                  {"username": 123, "filesystem_path": "vfs.tar"},
                                  {"username": "a\nb", "filesystem_path": "vfs.tar"},
                                  {"username": "user", "filesystem_path": []},
                                  {"username": "user", "filesystem_path": ""},
                                  {"username": "user", "filesystem_path": "x\0y"}])
def test_invalid_config(config, data):
    path, _ = config
    path.write_text(json.dumps(data), encoding="utf-8")
    with pytest.raises(ValueError):
        load_config(path)


def test_invalid_json(config, capsys):
    path, _ = config
    path.write_text("{broken", encoding="utf-8")
    assert main([str(path)]) == 1
    assert "Ошибка запуска" in capsys.readouterr().err


def test_missing_config(tmp_path, capsys):
    assert main([str(tmp_path / "missing.json")]) == 1
    assert "Ошибка запуска" in capsys.readouterr().err


def test_missing_archive_is_not_created(config, capsys):
    path, archive = config
    archive.unlink()
    assert main([str(path)]) == 1
    assert not archive.exists()
    assert "Архив виртуальной файловой системы не найден" in capsys.readouterr().err


def test_corrupt_archive(config, capsys, monkeypatch):
    path, archive = config
    archive.write_bytes(b"not a tar")
    app = Mock()
    monkeypatch.setattr("main.Application", app)
    assert main([str(path)]) == 1
    app.assert_not_called()
    assert archive.read_bytes() == b"not a tar"
    assert "Ошибка запуска" in capsys.readouterr().err


@pytest.mark.parametrize("fail", [False, True])
def test_archive_closed_and_changes_saved(config, monkeypatch, fail, capsys):
    path, archive_path = config
    archives = []

    class TestApplication:
        def __init__(self, shell):
            self.shell = shell
            archives.append(shell.filesystem)
            shell.link(Mock())

        def run(self):
            self.shell.command_dispatcher("touch saved.txt")
            if fail:
                raise TclError("test GUI error")

    monkeypatch.setattr("main.Application", TestApplication)
    assert main([str(path)]) == int(fail)
    assert archives[0].closed
    assert archives[0].fileobj.closed
    with TarFile.open(archive_path, "r:") as reader:
        assert reader.getmember("saved.txt").size == 0
    if fail:
        assert "test GUI error" in capsys.readouterr().err


def test_missing_argument(capsys):
    with pytest.raises(SystemExit) as exc:
        main([])
    assert exc.value.code == 2
    assert "usage:" in capsys.readouterr().err


@pytest.mark.parametrize("close_by_command", [False, True])
def test_gui_returns_to_caller(config, close_by_command):
    _, archive_path = config
    with TarFile.open(archive_path, "a") as archive:
        shell = Terminal("user", archive_path, archive)
        try:
            app = Application(shell)
        except TclError as exc:
            if "display" in str(exc).lower():
                pytest.skip(f"Нет доступного дисплея: {exc}")
            raise
        try:
            if close_by_command:
                app.root.after(0, lambda: shell.command_dispatcher("exit"))
            else:
                app.root.after(0, app.exit)
            app.run()
            assert app._closed
            assert not archive.closed
            app.exit()  # повторный вызов не разрушает окно повторно
        finally:
            app.exit()


def test_main_entry_point(tmp_path, monkeypatch, capsys):
    import runpy
    import sys
    from pathlib import Path

    main_file = Path(__file__).with_name("main.py")
    monkeypatch.setattr(sys, "argv", [str(main_file), str(tmp_path / "missing.json")])
    with pytest.raises(SystemExit) as exc:
        runpy.run_path(str(main_file), run_name="__main__")
    assert exc.value.code == 1
    assert "Ошибка запуска" in capsys.readouterr().err
