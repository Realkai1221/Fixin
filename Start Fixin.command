#!/bin/zsh
set -eu
umask 077
cd -- "${0:A:h}"
python_path=/Library/Frameworks/Python.framework/Versions/3.14/bin/python3.14
if [[ ! -x "$python_path" ]]; then
  python_path="$(command -v python3.14)" || {
    print -u2 "请先从 python.org 安装 Python 3.14。"
    exit 1
  }
fi
exec "$python_path" scripts/launch.py "$@"
