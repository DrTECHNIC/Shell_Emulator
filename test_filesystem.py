"""Граничные случаи работы виртуальной файловой системы."""

from io import BytesIO
from tarfile import DIRTYPE, LNKTYPE, TarFile, TarInfo
from unittest.mock import Mock

import pytest

from filesystem import VirtualFileSystem
from terminal import Terminal


@pytest.fixture
def vfs(tmp_path):
    path = tmp_path / "vfs.tar"
    with TarFile.open(path, "w") as archive:
        root = TarInfo(".")
        root.type = DIRTYPE
        archive.addfile(root)
        for name, content in (("./nested//file.txt", b"first"),
                              ("nested/file.txt", b"last"),
                              ("file.txt", b"line\r\nnext\n"),
                              ("../outside.txt", b"outside")):
            member = TarInfo(name)
            member.size = len(content)
            archive.addfile(member, BytesIO(content))
        link = TarInfo("hardlink")
        link.type = LNKTYPE
        link.linkname = "file.txt"
        archive.addfile(link)
    with TarFile.open(path, "a") as archive:
        yield VirtualFileSystem(path, archive)


def test_explicit_root_and_normalized_names(vfs):
    assert vfs.list_path("") == "file.txt\nhardlink\nnested"
    assert vfs.list_path("nested/") == "file.txt"
    assert vfs.directory_path("nested/", "../../") == ""
    assert vfs.read_text("", "/nested/file.txt") == "last"


@pytest.mark.parametrize("path", ["", "bad\0name"])
@pytest.mark.parametrize("method", ["list_path", "directory_path", "touch", "read_text"])
def test_invalid_virtual_path(vfs, path, method):
    before = vfs.filesystem.getnames()
    with pytest.raises(ValueError, match="Некорректный путь"):
        getattr(vfs, method)("", path)
    assert vfs.filesystem.getnames() == before


def test_read_preserves_line_endings(vfs):
    assert vfs.read_text("", "file.txt") == "line\r\nnext\n"


@pytest.mark.parametrize("method", ["touch", "read_text"])
def test_hardlink_is_not_a_regular_file(vfs, method):
    with pytest.raises(ValueError, match="обычным файлом"):
        getattr(vfs, method)("", "hardlink")


def test_touch_in_implicit_directory(vfs):
    vfs.touch("nested/", "new.txt")
    assert vfs.list_path("nested/") == "file.txt\nnew.txt"
    assert vfs.read_text("nested/", "new.txt") == ""
    assert vfs.read_text("nested/", "file.txt") == "last"


@pytest.mark.parametrize("command, method", [("ls", "list_path"),
                                             ("cd nested", "directory_path"),
                                             ("touch new.txt", "touch"),
                                             ("cat file.txt", "read_text")])
def test_io_failure_is_reported(vfs, monkeypatch, command, method):
    shell = Terminal("user", vfs.archive_path, vfs.filesystem)
    shell.link(Mock())
    shell.path = "nested/"
    before = vfs.filesystem.getnames()
    monkeypatch.setattr(shell.vfs, method, Mock(side_effect=OSError("I/O failure")))
    shell.command_dispatcher(command)
    shell.application.print.assert_called_once_with("I/O failure", "error")
    assert shell.path == "nested/"
    assert vfs.filesystem.getnames() == before
