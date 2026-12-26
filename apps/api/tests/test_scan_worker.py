"""Scan worker: which files it picks, the batch limit, and the status it writes (storage and scanners faked)."""
import subprocess
import types

import psycopg
import pytest

from db import seed
from db.seed import sid
from modules.messaging import scan_worker

TID = sid("thread:cara")
EICAR = b"EICAR-TEST"


class FakeBody:
    def __init__(self, data): self.data = data
    def iter_chunks(self, chunk_size): yield self.data


class FakeS3:
    def __init__(self, objects): self.objects = objects
    def get_object(self, Bucket, Key):
        data = self.objects[Key]
        return {"ContentLength": len(data), "Body": FakeBody(data)}


@pytest.fixture
def env(db_url, monkeypatch):
    seed.run(db_url)
    monkeypatch.setenv("DATABASE_URL", db_url)
    objects = {}
    monkeypatch.setattr(scan_worker, "storage", lambda: (FakeS3(objects), "bucket"))

    def fake_run(cmd, **kw):
        if cmd[0] == "file":
            return types.SimpleNamespace(stdout="text/plain\n")
        data = open(cmd[-1], "rb").read()
        return types.SimpleNamespace(returncode=1 if EICAR in data else 0)
    monkeypatch.setattr(subprocess, "run", fake_run)
    return db_url, objects


def add(url, objects, name, data, *, completed=True, expired=False, mime="text/plain", size=None):
    with psycopg.connect(url) as c:
        fid = c.execute("""INSERT INTO files(storage_key,original_name,mime_type,size_bytes,uploaded_by)
            VALUES (%s,%s,%s,%s,%s) RETURNING id""", (f"k/{name}", name, mime, len(data) if size is None else size, sid("user:riya"))).fetchone()[0]
        c.execute("""INSERT INTO chat_uploads(file_id,thread_id,expires_at,completed_at)
            VALUES (%s,%s,now() + CASE WHEN %s THEN interval '-1 hour' ELSE interval '1 day' END,
                    CASE WHEN %s THEN now() ELSE NULL END)""", (fid, TID, expired, completed))
    objects[f"k/{name}"] = data
    return fid


def status(url, fid):
    with psycopg.connect(url) as c:
        return c.execute("SELECT scan_status FROM files WHERE id=%s", (fid,)).fetchone()[0]


def test_picks_only_completed_unexpired_pending_and_marks_results(env):
    url, objects = env
    ok = add(url, objects, "ok.txt", b"hello")
    bad = add(url, objects, "bad.txt", EICAR)
    skipped = add(url, objects, "incomplete.txt", b"x", completed=False)
    expired = add(url, objects, "expired.txt", b"x", expired=True)
    wrong_size = add(url, objects, "size.txt", b"abc", size=99)
    assert scan_worker.scan_batch(10) == 3
    assert status(url, ok) == "clean"
    assert status(url, bad) == "infected"
    assert status(url, wrong_size) == "failed"
    assert status(url, skipped) == "pending"
    assert status(url, expired) == "pending"
    assert scan_worker.scan_batch(10) == 0


def test_batch_limit_leaves_the_rest_pending(env):
    url, objects = env
    ids = [add(url, objects, f"f{i}.txt", b"hello") for i in range(3)]
    assert scan_worker.scan_batch(2) == 2
    assert sorted(status(url, i) for i in ids) == ["clean", "clean", "pending"]
    assert scan_worker.scan_batch(2) == 1
