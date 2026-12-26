import psycopg
from psycopg.rows import dict_row

from modules.company import storage_sweeper


class Storage:
    def __init__(self):
        self.deleted = []

    def delete_object(self, Bucket, Key):
        if Key == "broken":
            raise RuntimeError("unavailable")
        self.deleted.append(Key)


def test_sweep_deletes_queued_objects_and_keeps_failures_queued(db_url, monkeypatch):
    fake = Storage()
    monkeypatch.setattr(storage_sweeper, "storage", lambda: (fake, "bucket"))
    with psycopg.connect(db_url, row_factory=dict_row) as conn:
        assert storage_sweeper.sweep(conn) == {"objects_deleted": 0, "objects_failed": 0}
        conn.execute("INSERT INTO storage_delete_queue(storage_key,reason) VALUES ('a','test'),('broken','test')")
        assert storage_sweeper.sweep(conn) == {"objects_deleted": 1, "objects_failed": 1}
        assert storage_sweeper.sweep(conn) == {"objects_deleted": 0, "objects_failed": 1}
        left = conn.execute("SELECT storage_key,attempts FROM storage_delete_queue WHERE deleted_at IS NULL").fetchall()
    assert fake.deleted == ["a"]
    assert left == [{"storage_key": "broken", "attempts": 2}]
