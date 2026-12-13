"""Обработка команд виртуальной оболочки."""

import shlex
from tarfile import TarFile, TarInfo, TarError
from time import time


class Terminal:
    def __init__(self, name, fs_path, file_system: TarFile):
        self.username = name
        self.fs_path = fs_path
        self.filesystem = file_system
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

    def _entries(self):
        """Индекс записей TAR, включая неявные родительские директории."""
        entries = {"": None}
        for member in self.filesystem.getmembers():
            parts = member.name.split("/")
            # Некорректные имена архива не становятся виртуальными путями.
            if member.name.startswith("/") or ".." in parts or "\0" in member.name:
                continue
            parts = [part for part in parts if part not in ("", ".")]
            if not parts:
                continue
            for length in range(1, len(parts)):
                entries.setdefault("/".join(parts[:length]), None)
            entries["/".join(parts)] = member
        return entries

    @staticmethod
    def _is_directory(entries, path):
        return path in entries and (entries[path] is None or entries[path].isdir())

    def _resolve_path(self, path, entries):
        """Разрешает POSIX-путь; переход выше корня оставляет пользователя в корне."""
        if not path or "\0" in path:
            raise ValueError("Некорректный путь.")
        parts = [] if path.startswith("/") else self.path.strip("/").split("/")
        parts = [part for part in parts if part]
        for component in path.split("/"):
            current = "/".join(parts)
            if not self._is_directory(entries, current):
                raise ValueError(f"Директория не найдена: /{current}")
            if component == "..":
                if parts:
                    parts.pop()
            elif component not in ("", "."):
                parts.append(component)
        return "/".join(parts)

    def ls(self, args):
        if not self._check_args(args, 0, 1, "ls [путь]"):
            return
        try:
            entries = self._entries()
            path = self._resolve_path(args[0], entries) if args else self.path.rstrip("/")
            if path not in entries:
                raise ValueError("Файл или директория не найдены.")
            if self._is_directory(entries, path):
                prefix = path + "/" if path else ""
                names = {name[len(prefix):].split("/", 1)[0] for name in entries
                         if name.startswith(prefix) and name != path}
                output = "\n".join(sorted(names - {""}))
            else:
                output = args[0] if args else path
            self.application.print(output, "command")
        except (OSError, TarError, ValueError) as exc:
            self._error(str(exc))

    def cd(self, args):
        if not self._check_args(args, 0, 1, "cd [путь]"):
            return None
        if not args:
            return ""
        try:
            entries = self._entries()
            path = self._resolve_path(args[0], entries)
            if not self._is_directory(entries, path):
                raise ValueError("Директория не найдена.")
            return path + "/" if path else ""
        except (OSError, TarError, ValueError) as exc:
            self._error(str(exc))
            return None

    def touch(self, args):
        if not self._check_args(args, 1, 1, "touch <путь>"):
            return
        try:
            entries = self._entries()
            path = self._resolve_path(args[0], entries)
            if path in entries:
                member = entries[path]
                if member is not None and member.isfile():
                    # По заданию touch создаёт файл, не меняя существующее содержимое.
                    return
                raise ValueError("Указанный путь не является обычным файлом.")
            member = TarInfo(path)
            member.mtime = int(time())
            self.filesystem.addfile(member)
            self.filesystem.fileobj.flush()
        except (OSError, TarError, ValueError) as exc:
            self._error(str(exc))

    def cat(self, args):
        if not self._check_args(args, 1, 1, "cat <путь>"):
            return
        try:
            entries = self._entries()
            path = self._resolve_path(args[0], entries)
            if path not in entries:
                raise ValueError("Файл не найден в архиве.")
            member = entries[path]
            if member is None or not member.isfile():
                raise ValueError("Указанный путь не является обычным файлом.")
            # TAR открыт для добавления; для чтения нужен отдельный дескриптор.
            self.filesystem.fileobj.flush()
            with TarFile.open(self.fs_path, "r:") as reader:
                with reader.extractfile(member.name) as source:
                    content = source.read().decode("UTF-8")
            self.application.print(content, "command")
        except (OSError, TarError, ValueError, KeyError) as exc:
            self._error(str(exc))
