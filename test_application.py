"""Проверки ввода, вывода и команд в настоящем окне Tkinter."""

from io import BytesIO
from tarfile import TarFile, TarInfo
import tkinter as tk

import pytest

from application import Application
from terminal import Terminal


@pytest.fixture
def app(tmp_path):
    path = tmp_path / "vfs.tar"
    with TarFile.open(path, "w") as archive:
        content = "Привет".encode("utf-8")
        member = TarInfo("docs/my file.txt")
        member.size = len(content)
        archive.addfile(member, BytesIO(content))
    with TarFile.open(path, "a") as archive:
        try:
            window = Application(Terminal("user", path, archive))
        except tk.TclError as exc:
            if "display" in str(exc).lower():
                pytest.skip(f"Нет доступного дисплея: {exc}")
            raise
        window.root.withdraw()
        try:
            yield window
        finally:
            window.exit()


def submit(app, command):
    app.input.insert(0, command)
    app.read(None)


def output(app):
    return app.output.get("1.0", "end-1c")


def test_empty_input_prints_prompt(app):
    submit(app, "  ")
    assert app.input.get() == ""
    assert output(app) == "user:~$\n"
    assert str(app.output.cget("state")) == "disabled"
    assert "input" in app.output.tag_names("1.0")


def test_commands_and_prompt_follow_current_directory(app):
    submit(app, "cd docs")
    submit(app, 'cat "my file.txt"')
    assert app.terminal.path == "docs/"
    assert app.input.get() == ""
    assert output(app) == 'user:~$ cd docs\nuser:~docs/$ cat "my file.txt"\nПривет\n'
    assert "command" in app.output.tag_names("3.0")
    assert str(app.output.cget("state")) == "disabled"


def test_error_tag_and_recovery(app):
    submit(app, "cat missing")
    assert "Файл не найден в архиве." in output(app)
    assert "error" in app.output.tag_names("2.0")
    submit(app, "ls")
    assert output(app).endswith("user:~$ ls\ndocs\n")
    assert "command" in app.output.tag_names("4.0")
    assert str(app.output.cget("state")) == "disabled"


def test_touch_and_read_through_gui(app):
    submit(app, 'touch "docs/new file.txt"')
    submit(app, 'ls docs')
    assert output(app).endswith("my file.txt\nnew file.txt\n")
    submit(app, 'cat "docs/new file.txt"')
    assert output(app).endswith('user:~$ cat "docs/new file.txt"\n\n')
    assert app.terminal.filesystem.getmember("docs/new file.txt").size == 0


def test_exit_from_input(app):
    submit(app, "exit")
    assert app._closed
    assert not app.terminal.filesystem.closed
