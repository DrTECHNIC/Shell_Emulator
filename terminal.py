"""Обработка команд виртуальной оболочки."""

import shlex
from tarfile import TarFile, TarError

from filesystem import VirtualFileSystem


class Terminal:
    def __init__(self, name, fs_path, file_system: TarFile):
        self.username = name
        self.fs_path = fs_path
        self.filesystem = file_system
        self.vfs = VirtualFileSystem(fs_path, file_system)
        self.path = ""
        self.application = None

    def link(self, app):
        self.application = app

    def command_dispatcher(self, string):
        try:
            line = shlex.split(string)
        except ValueError:
            self._error("Некорректный синтаксис команды.")
            return
        if not line:
            return

        command, args = line[0], line[1:]
        if command == "exit":
            if self._check_args(args, 0, 0, "exit"):
                self.application.exit()
        elif command == "ls":
            self.ls(args)
        elif command == "cd":
            new_path = self.cd(args)
            if new_path is not None:
                self.path = new_path
        elif command == "touch":
            self.touch(args)
        elif command == "cat":
            self.cat(args)
        else:
            self._error("Работа данной команды не предусмотрена в данном эмуляторе.")

    def _error(self, message):
        self.application.print(message, "error")

    def _check_args(self, args, minimum, maximum, usage):
        if not minimum <= len(args) <= maximum:
            self._error(f"Использование: {usage}")
            return False
        return True

    def ls(self, args):
        if not self._check_args(args, 0, 1, "ls [путь]"):
            return
        try:
            output = self.vfs.list_path(self.path, args[0] if args else None)
        except (OSError, TarError, ValueError) as exc:
            self._error(str(exc))
        else:
            self.application.print(output, "command")

    def cd(self, args):
        if not self._check_args(args, 0, 1, "cd [путь]"):
            return None
        if not args:
            return ""
        try:
            return self.vfs.directory_path(self.path, args[0])
        except (OSError, TarError, ValueError) as exc:
            self._error(str(exc))
            return None

    def touch(self, args):
        if not self._check_args(args, 1, 1, "touch <путь>"):
            return
        try:
            self.vfs.touch(self.path, args[0])
        except (OSError, TarError, ValueError) as exc:
            self._error(str(exc))

    def cat(self, args):
        if not self._check_args(args, 1, 1, "cat <путь>"):
            return
        try:
            content = self.vfs.read_text(self.path, args[0])
        except (OSError, TarError, ValueError, KeyError) as exc:
            self._error(str(exc))
        else:
            self.application.print(content, "command")
