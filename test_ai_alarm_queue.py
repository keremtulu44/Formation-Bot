"""AI işi deposu: kalıcı geçişler, tekrar ve restart güvenliği."""
from concurrent.futures import ThreadPoolExecutor

import pytest

from ai_prompt.alarm_queue import AlarmJobStore


def test_restart_retries_unfinished_ai_but_preserves_ready(tmp_path):
    path = tmp_path / "jobs.sqlite"
    store = AlarmJobStore(path)
    assert store.submit("a", "dm:1", {"event": "a"})
    assert store.submit("b", "dm:1", {"event": "b"})
    first = store.claim()
    assert first["id"] == "a"
    assert store.ready("a", {"text": "AI sonucu"})
    assert store.claim()["id"] == "b"
    store.close()
    store = AlarmJobStore(path)
    assert store.ready_jobs()[0]["result"] == {"text": "AI sonucu"}
    assert store.claim()["id"] == "b"
    assert store.complete("a")
    assert not store.complete("a")
    store.close()


def test_duplicate_target_and_exclusive_process_lock(tmp_path):
    path = tmp_path / "jobs.sqlite"
    store = AlarmJobStore(path)
    assert store.submit("a", "dm:1", {"x": 1})
    assert not store.submit("a", "dm:1", {"x": 2})
    with pytest.raises(ValueError):
        store.submit("a", "dm:2", {"x": 1})
    with pytest.raises(RuntimeError):
        AlarmJobStore(path)
    store.close()
    other = AlarmJobStore(path)
    other.close()


def test_simultaneous_claims_are_distinct(tmp_path):
    store = AlarmJobStore(tmp_path / "jobs.sqlite")
    for i in range(40):
        store.submit(str(i), "dm:1", {"i": i})
    with ThreadPoolExecutor(max_workers=8) as pool:
        rows = list(pool.map(lambda _: store.claim(), range(50)))
    ids = [row["id"] for row in rows if row]
    assert len(ids) == len(set(ids)) == 40
    assert store.counts()["running"] == 40
    store.close()


def test_malformed_json_is_rejected_before_enqueue(tmp_path):
    store = AlarmJobStore(tmp_path / "jobs.sqlite")
    with pytest.raises(ValueError):
        store.submit("a", "dm:1", {"price": float("nan")})
    assert store.counts() == {}
    store.close()


def test_timeout_handoff_ignores_late_ai_result(tmp_path):
    import threading
    from ai_prompt.alarm_queue import AlarmJobWorker

    store = AlarmJobStore(tmp_path / "jobs.sqlite")
    store.submit("a", "dm:1", {"event": "a"})
    started, release, sent = threading.Event(), threading.Event(), threading.Event()
    received = []
    def process(job):
        started.set()
        release.wait(3)
        return {"text": "late"}
    def handoff(job):
        received.append(job)
        sent.set()
        return True
    worker = AlarmJobWorker(store, process, handoff, timeout=0.1, interval=0.01)
    worker.start()
    try:
        assert started.wait(2)
        assert sent.wait(2)
        assert received[0]["error"] == "timeout"
        assert received[0]["result"] == {}
        release.set()
        for thread in list(worker._orphaned):
            thread.join(2)
        assert store.counts().get("complete") == 1
        assert store.ready_jobs() == []
    finally:
        release.set()
        worker.stop()
        store.close()


def test_handoff_failure_remains_ready_for_retry(tmp_path):
    import threading
    from ai_prompt.alarm_queue import AlarmJobWorker

    store = AlarmJobStore(tmp_path / "jobs.sqlite")
    store.submit("a", "dm:1", {})
    tried = threading.Event()
    def handoff(job):
        tried.set()
        return False
    worker = AlarmJobWorker(store, lambda job: {"text": "ok"}, handoff, interval=0.01)
    worker.start()
    try:
        assert tried.wait(2)
        assert len(store.ready_jobs()) == 1
    finally:
        worker.stop()
        store.close()


def test_frame_snapshot_roundtrip_keeps_prices_timezone_and_source():
    import pandas as pd
    from pandas.testing import assert_frame_equal
    from ai_prompt.alarm_queue import encode_frame, decode_frame

    frame = pd.DataFrame({"open": [1.25, 1.5], "volume": [10.0, 0.0]},
                         index=pd.date_range("2026-12-02 10:30", periods=2, freq="h", tz="Europe/Istanbul"))
    frame.attrs["veri_kaynagi"] = "test"
    restored = decode_frame(encode_frame(frame))
    assert_frame_equal(restored, frame, check_freq=False, check_dtype=False)
    assert restored.attrs["veri_kaynagi"] == "test"


def test_timeout_budget_survives_restart(tmp_path):
    import threading
    import time
    from ai_prompt.alarm_queue import AlarmJobWorker

    path = tmp_path / "jobs.sqlite"
    store = AlarmJobStore(path)
    store.submit("a", "dm:1", {})
    assert store.claim()
    with store._db:
        store._db.execute("UPDATE jobs SET started=? WHERE id='a'", (time.time() - 500,))
    store.close()
    store = AlarmJobStore(path)
    sent = threading.Event()
    result = []
    def process(job):
        raise AssertionError("expired job must not start again")
    def handoff(job):
        result.append(job)
        sent.set()
        return True
    worker = AlarmJobWorker(store, process, handoff, timeout=420, interval=0.01)
    worker.start()
    try:
        assert sent.wait(2)
        assert result[0]["error"] == "timeout"
    finally:
        worker.stop()
        store.close()


def test_hung_ai_does_not_stop_next_job_after_timeout(tmp_path):
    import threading
    from ai_prompt.alarm_queue import AlarmJobWorker

    store = AlarmJobStore(tmp_path / "jobs.sqlite")
    store.submit("a", "dm:1", {})
    store.submit("b", "dm:1", {})
    release, second_done = threading.Event(), threading.Event()
    def process(job):
        if job["id"] == "a":
            release.wait(3)
        return {"text": job["id"]}
    def handoff(job):
        if job["id"] == "b":
            second_done.set()
        return True
    worker = AlarmJobWorker(store, process, handoff, timeout=0.1, interval=0.01)
    worker.start()
    try:
        assert second_done.wait(2)
    finally:
        release.set()
        for thread in list(worker._orphaned):
            thread.join(2)
        worker.stop()
        store.close()
