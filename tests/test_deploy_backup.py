from contextlib import closing
from io import BytesIO
from pathlib import Path
import sqlite3
import subprocess
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from cafe_server import prepare_database
from deploy import backup


class BackupTests(unittest.TestCase):
    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.database = self.root / "live.sqlite3"
        prepare_database(self.database)

    def test_snapshot_includes_wal_and_restores_without_replacing_existing_file(self):
        with closing(sqlite3.connect(self.database)) as db:
            db.execute("PRAGMA wal_autocheckpoint=0")
            db.execute("INSERT INTO cafe_accounts VALUES(?,?,?,?,?)", ("sample", "sample", "样例", b"salt", b"unused"))
            db.commit()
            self.assertTrue(Path(str(self.database) + "-wal").exists())
            stream = BytesIO()
            backup.export_database(self.database, stream)
        target = self.root / "restored.sqlite3"
        stream.seek(0)
        backup.receive_database(target, stream)
        with closing(sqlite3.connect(target)) as checked:
            self.assertEqual(checked.execute("SELECT name FROM cafe_accounts").fetchone()[0], "样例")
        self.assertEqual(target.stat().st_mode & 0o777, 0o600)
        with self.assertRaises(FileExistsError):
            backup.receive_database(target, BytesIO(b"second copy"))
        damaged = self.root / "invalid.sqlite3"
        with self.assertRaises((sqlite3.DatabaseError, ValueError)):
            backup.receive_database(damaged, BytesIO(b"interrupted transfer"))
        self.assertFalse(damaged.exists())

    def test_failed_export_preserves_last_daily_backup(self):
        out = self.root / "backups"
        stream = BytesIO()
        backup.export_database(self.database, stream)
        def deliver(*args, stdout, **kwargs):
            stdout.write(stream.getvalue())
        with patch.object(backup.subprocess, "run", side_effect=deliver):
            saved = backup.backup_container("example-cafe", out, True)
        previous = saved.read_bytes()
        with patch.object(backup.subprocess, "run", side_effect=subprocess.CalledProcessError(1, "docker")):
            with self.assertRaises(subprocess.CalledProcessError):
                backup.backup_container("example-cafe", out, True)
        self.assertEqual(saved.read_bytes(), previous)
        self.assertEqual(list(out.iterdir()), [saved])
        self.assertEqual(saved.stat().st_mode & 0o777, 0o600)

    def test_rejects_incomplete_source_before_allocating_restore_volume(self):
        missing = self.root / "missing.sqlite3"
        with self.assertRaises(sqlite3.OperationalError):
            backup.export_database(missing, BytesIO())
        self.assertFalse(missing.exists())
        with closing(sqlite3.connect(self.database)) as db:
            db.execute("PRAGMA journal_mode=WAL")
            db.execute("SELECT count(*) FROM cafe_accounts").fetchone()
            with patch.object(backup.subprocess, "check_output") as create:
                with self.assertRaises(ValueError):
                    backup.restore_to_new_volume("example-cafe", self.database)
                create.assert_not_called()


if __name__ == "__main__":
    unittest.main()
