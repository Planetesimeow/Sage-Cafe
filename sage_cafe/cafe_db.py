"""SQLite connections used by the local café server and its background jobs."""
import sqlite3
import threading


# Opening a file while another thread closes its last WAL handle can deadlock
# inside the macOS SQLite VFS. Queries and transactions still run concurrently.
_connection_lifecycle = threading.RLock()


class _CafeConnection(sqlite3.Connection):
    def close(self):
        with _connection_lifecycle:
            super().close()


def connection(path):
    with _connection_lifecycle:
        db = sqlite3.connect(path, isolation_level=None, timeout=12, factory=_CafeConnection)
    try:
        db.row_factory = sqlite3.Row
        db.execute('PRAGMA foreign_keys = ON')
    except BaseException:
        db.close()
        raise
    return db
