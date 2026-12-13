"""Операции с виртуальной файловой системой в TAR-архиве."""

from tarfile import TarFile, TarInfo
from time import time


class VirtualFileSystem:
    """Работает с открытым архивом, не владея его основным дескриптором."""

    def __init__(self, archive_path, archive: TarFile):
        self.archive_path = archive_path
        self.filesystem = archive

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

    def _resolve_path(self, path, entries, current_dir):
        """Разрешает POSIX-путь; переход выше корня оставляет пользователя в корне."""
        if not path or "\0" in path:
            raise ValueError("Некорректный путь.")
        parts = [] if path.startswith("/") else current_dir.strip("/").split("/")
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

    def list_path(self, current_dir, path=None):
        """Возвращает отсортированное содержимое директории или имя файла."""
        entries = self._entries()
        resolved = (self._resolve_path(path, entries, current_dir)
                    if path is not None else current_dir.rstrip("/"))
        if resolved not in entries:
            raise ValueError("Файл или директория не найдены.")
        if not self._is_directory(entries, resolved):
            return path if path is not None else resolved
        prefix = resolved + "/" if resolved else ""
        names = {name[len(prefix):].split("/", 1)[0] for name in entries
                 if name.startswith(prefix) and name != resolved}
        return "\n".join(sorted(names - {""}))

    def directory_path(self, current_dir, path):
        """Возвращает существующий виртуальный путь к директории."""
        entries = self._entries()
        resolved = self._resolve_path(path, entries, current_dir)
        if not self._is_directory(entries, resolved):
            raise ValueError("Директория не найдена.")
        return resolved + "/" if resolved else ""

    def touch(self, current_dir, path):
        """Создаёт пустой файл; существующие файлы не меняются."""
        entries = self._entries()
        resolved = self._resolve_path(path, entries, current_dir)
        if resolved in entries:
            member = entries[resolved]
            if member is not None and member.isfile():
                return
            raise ValueError("Указанный путь не является обычным файлом.")
        member = TarInfo(resolved)
        member.mtime = int(time())
        self.filesystem.addfile(member)
        self.filesystem.fileobj.flush()

    def read_text(self, current_dir, path):
        """Читает обычный файл в UTF-8 без распаковки архива."""
        entries = self._entries()
        resolved = self._resolve_path(path, entries, current_dir)
        if resolved not in entries:
            raise ValueError("Файл не найден в архиве.")
        member = entries[resolved]
        if member is None or not member.isfile():
            raise ValueError("Указанный путь не является обычным файлом.")
        # Для чтения архива, открытого на добавление, используется отдельный дескриптор.
        self.filesystem.fileobj.flush()
        with TarFile.open(self.archive_path, "r:") as reader:
            with reader.extractfile(member.name) as source:
                return source.read().decode("UTF-8")
