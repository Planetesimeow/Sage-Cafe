"""Configure the dedicated DeepSeek credential from a local interactive terminal."""

import getpass
import os
import sys
import tempfile
from pathlib import Path


KEY_FILE = Path.home() / ".config" / "eju-toefl-practice" / "deepseek.key"


def read_key():
    value = os.environ.get("EJU_TOEFL_DEEPSEEK_KEY", "").strip()
    if not value and KEY_FILE.is_file():
        if KEY_FILE.stat().st_mode & 0o077:
            raise ValueError(f"请先执行 chmod 600 '{KEY_FILE}'，再启动实测。")
        value = KEY_FILE.read_text(encoding="utf-8").strip()
    if not value:
        raise ValueError("尚未配置本项目的 DeepSeek 密钥。请在本机终端运行 configure_key.py。")
    if any(character.isspace() for character in value):
        raise ValueError("密钥格式有误，请通过 configure_key.py 重新录入。")
    return value


def main():
    if not sys.stdin.isatty():
        raise SystemExit("请从自己的交互式终端运行，以便隐藏输入。")
    value = getpass.getpass("DeepSeek API key（输入隐藏）: ").strip()
    if not value or any(character.isspace() for character in value):
        raise SystemExit("密钥为空或含空白。")
    KEY_FILE.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(mode="w", dir=KEY_FILE.parent, delete=False) as handle:
        handle.write(value)
    os.replace(handle.name, KEY_FILE)
    print("已保存本项目专用凭据，可开始实测。")


if __name__ == "__main__":
    main()
