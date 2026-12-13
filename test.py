"""Регрессионные тесты обязательных команд оболочки."""

from io import BytesIO
from tarfile import TarFile, TarInfo, DIRTYPE, SYMTYPE
from unittest.mock import Mock

import pytest

from terminal import Terminal


@pytest.fixture
def terminal(tmp_path):
    archive = tmp_path / "vfs.tar"
    with TarFile.open(archive, "w") as filesystem:
        for name in ("dir_1", "dir_2", "empty"):
            member = TarInfo(name)
            member.type = DIRTYPE
            filesystem.addfile(member)
        for name, content in (("dir_1/file.txt", b"hello\n"),
                              ("dir_1/my file.txt", "Привет".encode("UTF-8")),
                              ("dir_2/other.txt", b"other"),
                              ("implicit/nested.txt", b"nested"),
                              ("binary.bin", b"\xff")):
            member = TarInfo(name)
            member.size = len(content)
            filesystem.addfile(member, BytesIO(content))
        member = TarInfo("link")
        member.type = SYMTYPE
        member.linkname = "/etc/passwd"
        filesystem.addfile(member)
    with TarFile.open(archive, "a") as filesystem:
        shell = Terminal("user", archive, filesystem)
        shell.link(Mock())
        yield shell


def test_init_and_link(terminal):
    shell = Terminal("user", terminal.fs_path, terminal.filesystem)
    assert shell.username == "user"
    assert shell.path == ""
    assert shell.application is None
    assert shell.filesystem is terminal.filesystem
    shell.link(terminal.application)
    assert shell.application is terminal.application


def test_ls_root(terminal):
    terminal.command_dispatcher("ls")
    terminal.application.print.assert_called_once_with(
        "binary.bin\ndir_1\ndir_2\nempty\nimplicit\nlink", "command")


def test_ls_absolute_from_subdirectory(terminal):
    terminal.command_dispatcher("cd dir_1")
    terminal.command_dispatcher("ls /dir_2")
    terminal.application.print.assert_called_once_with("other.txt", "command")
    assert terminal.path == "dir_1/"


def test_ls_empty_directory(terminal):
    terminal.command_dispatcher("ls empty")
    terminal.application.print.assert_called_once_with("", "command")


def test_ls_missing_directory(terminal):
    terminal.command_dispatcher("ls missing")
    terminal.application.print.assert_called_once()
    assert terminal.application.print.call_args.args[1] == "error"


def test_ls_regular_file(terminal):
    terminal.command_dispatcher("ls dir_1/file.txt")
    terminal.application.print.assert_called_once_with("dir_1/file.txt", "command")


def test_cd_absolute_and_relative(terminal):
    terminal.command_dispatcher("cd dir_1")
    assert terminal.path == "dir_1/"
    terminal.command_dispatcher("cd /dir_2")
    assert terminal.path == "dir_2/"
    terminal.command_dispatcher("cd ..")
    assert terminal.path == ""


def test_cd_dot_and_root(terminal):
    terminal.command_dispatcher("cd dir_1")
    terminal.command_dispatcher("cd .")
    assert terminal.path == "dir_1/"
    terminal.command_dispatcher("cd /../..")
    assert terminal.path == ""
    terminal.command_dispatcher("cd dir_2")
    terminal.command_dispatcher("cd")
    assert terminal.path == ""


def test_cd_empty_and_implicit_directories(terminal):
    assert terminal.cd(["empty"]) == "empty/"
    assert terminal.cd(["implicit"]) == "implicit/"
    assert terminal.cd(["dir_1/.."]) == ""


@pytest.mark.parametrize("path", ["missing", "dir_1/file.txt", "dir_1/file.txt/..", "missing/.."])
def test_cd_invalid_does_not_change_directory(terminal, path):
    terminal.command_dispatcher("cd dir_2")
    terminal.command_dispatcher(f"cd /{path}")
    assert terminal.path == "dir_2/"
    terminal.application.print.assert_called_once()
    assert terminal.application.print.call_args.args[1] == "error"


def test_touch_creates_file_in_archive_only(terminal, tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    before = set(tmp_path.iterdir())
    terminal.command_dispatcher('touch "dir_1/new file.txt"')
    assert set(tmp_path.iterdir()) == before
    member = terminal.filesystem.getmember("dir_1/new file.txt")
    assert member.isfile() and member.size == 0
    terminal.command_dispatcher('cat "dir_1/new file.txt"')
    terminal.application.print.assert_called_once_with("", "command")


def test_touch_absolute_and_relative(terminal):
    terminal.command_dispatcher("cd dir_1")
    terminal.command_dispatcher("touch relative.txt")
    terminal.command_dispatcher("touch /dir_2/absolute.txt")
    assert "dir_1/relative.txt" in terminal.filesystem.getnames()
    assert "dir_2/absolute.txt" in terminal.filesystem.getnames()


def test_touch_existing_preserves_content_and_member_count(terminal):
    before = len(terminal.filesystem.getmembers())
    terminal.command_dispatcher("touch dir_1/file.txt")
    terminal.command_dispatcher("touch dir_1/file.txt")
    assert len(terminal.filesystem.getmembers()) == before
    terminal.command_dispatcher("cat dir_1/file.txt")
    terminal.application.print.assert_called_once_with("hello\n", "command")


@pytest.mark.parametrize("command", ["touch", "touch missing/file.txt", "touch empty",
                                     "touch link", "touch new/", "touch a b"])
def test_touch_invalid_does_not_add_members(terminal, command):
    before = terminal.filesystem.getnames()
    terminal.command_dispatcher(command)
    assert terminal.filesystem.getnames() == before
    terminal.application.print.assert_called_once()
    assert terminal.application.print.call_args.args[1] == "error"


def test_cat_relative(terminal):
    terminal.command_dispatcher("cd dir_1")
    terminal.command_dispatcher("cat file.txt")
    terminal.application.print.assert_called_once_with("hello\n", "command")


def test_cat_absolute_and_quoted(terminal):
    terminal.command_dispatcher("cd dir_2")
    terminal.command_dispatcher('cat "/dir_1/my file.txt"')
    terminal.application.print.assert_called_once_with("Привет", "command")


@pytest.mark.parametrize("command", ["cat", "cat missing", "cat empty", "cat link",
                                     "cat binary.bin", "cat a b"])
def test_cat_invalid(terminal, command):
    terminal.command_dispatcher(command)
    terminal.application.print.assert_called_once()
    assert terminal.application.print.call_args.args[1] == "error"


def test_exit_calls_application(terminal):
    terminal.command_dispatcher("exit")
    terminal.application.exit.assert_called_once_with()


def test_exit_rejects_arguments(terminal):
    terminal.command_dispatcher("exit unexpected")
    terminal.application.exit.assert_not_called()
    assert terminal.application.print.call_args.args[1] == "error"


def test_exit_with_whitespace(terminal):
    terminal.command_dispatcher("  exit  ")
    terminal.application.exit.assert_called_once_with()


def test_dispatch_empty(terminal):
    terminal.command_dispatcher("  \t")
    terminal.application.print.assert_not_called()
    terminal.application.exit.assert_not_called()


@pytest.mark.parametrize("command", ['cat "unclosed', "unknown", "cd a b", "ls a b"])
def test_dispatch_invalid(terminal, command):
    terminal.command_dispatcher(command)
    terminal.application.print.assert_called_once()
    assert terminal.application.print.call_args.args[1] == "error"


def test_archive_persists_after_close(terminal):
    terminal.command_dispatcher("touch persistent.txt")
    terminal.filesystem.close()
    with TarFile.open(terminal.fs_path, "r:") as reader:
        assert reader.getmember("persistent.txt").size == 0
        assert reader.extractfile("dir_1/file.txt").read() == b"hello\n"


def test_touch_long_unicode_name(terminal):
    name = "д" * 70 + ".txt"
    terminal.command_dispatcher(f'touch "{name}"')
    terminal.command_dispatcher(f'cat "{name}"')
    assert terminal.filesystem.getmember(name).size == 0
    terminal.application.print.assert_called_once_with("", "command")


def test_root_and_repeated_separators(terminal):
    terminal.command_dispatcher("cd //dir_1///")
    assert terminal.path == "dir_1/"
    terminal.command_dispatcher("ls /")
    terminal.application.print.assert_called_once_with(
        "binary.bin\ndir_1\ndir_2\nempty\nimplicit\nlink", "command")


def test_unsafe_archive_names_are_not_exposed(tmp_path):
    archive = tmp_path / "unsafe.tar"
    with TarFile.open(archive, "w") as filesystem:
        for name in ("../outside.txt", "/absolute.txt", "./valid.txt"):
            filesystem.addfile(TarInfo(name))
    with TarFile.open(archive, "a") as filesystem:
        shell = Terminal("user", archive, filesystem)
        shell.link(Mock())
        shell.command_dispatcher("ls /")
        shell.application.print.assert_called_once_with("valid.txt", "command")
        shell.application.reset_mock()
        shell.command_dispatcher("cat /valid.txt")
        shell.application.print.assert_called_once_with("", "command")


def test_touch_read_only_archive_reports_error(terminal):
    terminal.filesystem.close()
    with TarFile.open(terminal.fs_path, "r:") as reader:
        shell = Terminal("user", terminal.fs_path, reader)
        shell.link(Mock())
        shell.command_dispatcher("touch new.txt")
        shell.application.print.assert_called_once()
        assert shell.application.print.call_args.args[1] == "error"
        assert "new.txt" not in reader.getnames()
