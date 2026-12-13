#!/bin/sh

script_dir=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd) || exit 1
if [ "$#" -eq 0 ]; then
    set -- "$script_dir/config.json"
fi
exec python3 "$script_dir/main.py" "$@"
