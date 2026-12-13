"""Запуск эмулятора и проверка конфигурации."""

import argparse
from contextlib import closing
import json
from pathlib import Path
import sys
from tarfile import TarFile, TarError
from tkinter import TclError

from application import Application
from terminal import Terminal


def load_config(config_file):
    """Читает JSON; относительный путь к архиву считается от каталога JSON."""
    config_path = Path(config_file).resolve()
    with config_path.open(encoding="utf-8") as source:
        data = json.load(source)
    if not isinstance(data, dict):
        raise ValueError("Конфигурация должна быть объектом JSON.")
    username = data.get("username")
    filesystem_path = data.get("filesystem_path")
    if (not isinstance(username, str) or not username.strip()
            or any(ord(char) < 32 or ord(char) == 127 for char in username)):
        raise ValueError("Поле username должно содержать непустое имя пользователя.")
    if not isinstance(filesystem_path, str) or not filesystem_path.strip() or "\0" in filesystem_path:
        raise ValueError("Поле filesystem_path должно содержать путь к архиву.")
    archive_path = (config_path.parent / filesystem_path).resolve()
    if not archive_path.is_file():
        raise FileNotFoundError(f"Архив виртуальной файловой системы не найден: {archive_path}")
    return username, archive_path


def main(argv=None):
    parser = argparse.ArgumentParser(description="Эмулятор командной оболочки")
    parser.add_argument("config", help="Путь к конфигурационному файлу JSON")
    args = parser.parse_args(argv)
    try:
        username, archive_path = load_config(args.config)
        # r+b не создаёт отсутствующий архив; closing завершает TAR и при ошибке GUI.
        with archive_path.open("r+b") as archive_file:
            with closing(TarFile.open(fileobj=archive_file, mode="a")) as archive:
                Application(Terminal(username, archive_path, archive)).run()
    except (OSError, ValueError, TarError, TclError, RuntimeError) as exc:
        print(f"Ошибка запуска: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
