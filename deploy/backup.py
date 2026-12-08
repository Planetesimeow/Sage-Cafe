"""Take a consistent snapshot of a running Sage Café container's account database."""
import argparse
from contextlib import closing
from datetime import datetime, timezone
import os
from pathlib import Path
import shutil
import sqlite3
import subprocess
import sys
import tempfile


def verify_snapshot(path):
    if any(Path(str(path) + suffix).exists() for suffix in ("-wal", "-shm", "-journal")):
        raise ValueError("请选择已经导出的独立快照文件。")
    with closing(sqlite3.connect(path.resolve().as_uri() + "?mode=ro&immutable=1", uri=True)) as db:
        required = {"cafe_accounts", "cafe_account_books", "exposures"}
        tables = {row[0] for row in db.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        if not required.issubset(tables):
            raise ValueError("快照缺少咖啡厅的账户、手帐或练习表。")
        if db.execute("PRAGMA integrity_check").fetchall() != [("ok",)]:
            raise ValueError("数据库完整性检查失败。")
        if db.execute("PRAGMA foreign_key_check").fetchone() is not None:
            raise ValueError("数据库外键检查失败。")


def export_database(source, output):
    with tempfile.TemporaryDirectory(prefix="cafe-snapshot-") as folder:
        path = Path(folder) / "snapshot.sqlite3"
        with closing(sqlite3.connect(source.resolve().as_uri() + "?mode=ro", uri=True)) as live:
            with closing(sqlite3.connect(path)) as snapshot:
                live.backup(snapshot, pages=256, sleep=0.05)
                snapshot.execute("PRAGMA journal_mode=DELETE").fetchone()
        verify_snapshot(path)
        with path.open("rb") as stream:
            shutil.copyfileobj(stream, output)


def receive_database(path, source):
    if any(path.parent.glob(path.name + "-*")):
        raise FileExistsError("目标目录已有 SQLite 的辅助文件。")
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    try:
        with os.fdopen(fd, "wb") as output:
            shutil.copyfileobj(source, output)
            output.flush()
            os.fsync(output.fileno())
        verify_snapshot(path)
    except BaseException:
        path.unlink(missing_ok=True)
        raise


def restore_to_new_volume(image, snapshot):
    verify_snapshot(snapshot)
    volume = subprocess.check_output(
        ["docker", "volume", "create", "--label", "sage-cafe.backup=restored"], text=True,
    ).strip()
    try:
        with snapshot.open("rb") as source:
            subprocess.run(
                ["docker", "run", "--rm", "-i", "--network", "none", "--volume", volume + ":/data",
                 "--entrypoint", "python", image, "-c", Path(__file__).read_text(), "--receive"],
                stdin=source, check=True,
            )
    except BaseException:
        subprocess.run(["docker", "volume", "rm", volume], stdout=subprocess.DEVNULL, check=False)
        raise
    return volume


def backup_container(container, directory, daily):
    directory.mkdir(parents=True, exist_ok=True, mode=0o700)
    now = datetime.now(timezone.utc)
    stamp = f"daily-{now.isoweekday()}" if daily else now.strftime("%Y%m%dT%H%M%S%fZ")
    target = directory / f"sage-cafe-{stamp}.sqlite3"
    fd, name = tempfile.mkstemp(dir=directory, prefix=".cafe-")
    pending = Path(name)
    try:
        with os.fdopen(fd, "wb") as output:
            subprocess.run(
                ["docker", "exec", "-i", container, "python", "-", "--stream"],
                input=Path(__file__).read_bytes(), stdout=output, check=True,
            )
            output.flush()
            os.fsync(output.fileno())
        verify_snapshot(pending)
        if daily:
            os.replace(pending, target)
        else:
            os.link(pending, target)
        descriptor = os.open(directory, os.O_RDONLY)
        try:
            os.fsync(descriptor)
        finally:
            os.close(descriptor)
        return target
    finally:
        pending.unlink(missing_ok=True)


if __name__ == "__main__":
    if sys.argv[1:] == ["--stream"]:
        export_database(Path(os.environ["CAFE_PRACTICE_DB"]), sys.stdout.buffer)
    elif sys.argv[1:] == ["--receive"]:
        receive_database(Path(os.environ["CAFE_PRACTICE_DB"]), sys.stdin.buffer)
    else:
        parser = argparse.ArgumentParser(description=__doc__)
        commands = parser.add_subparsers(dest="command", required=True)
        save = commands.add_parser("save", help="从运行中的咖啡厅保存快照")
        save.add_argument("container", help="咖啡厅应用容器的名称或 ID")
        save.add_argument("directory", type=Path, help="主机上的私有备份目录")
        save.add_argument("--daily", action="store_true", help="按 UTC 星期几轮换七份日备份")
        restore = commands.add_parser("restore", help="把快照恢复到新数据卷并输出卷名")
        restore.add_argument("image", help="已构建的咖啡厅镜像")
        restore.add_argument("snapshot", type=Path, help="已保存的 SQLite 文件")
        args = parser.parse_args()
        if args.command == "save":
            print(backup_container(args.container, args.directory, args.daily))
        else:
            print(restore_to_new_volume(args.image, args.snapshot))
