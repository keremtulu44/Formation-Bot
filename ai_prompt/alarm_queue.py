"""Yerel, yeniden başlatılabilir AI alarm işi deposu.

Bu sınıf tek başına alarm göndermez. İşleyici entegrasyonu yapılmadan canlı
akış değiştirilmez. SQLite diski ephemeral ise redeploy kalıcılığı yoktur.
"""
from __future__ import annotations

import fcntl
import json
import sqlite3
import threading
import time
from pathlib import Path
from typing import Any, Mapping


class AlarmJobStore:
    """Ağ işi sırasında veritabanı kilidi tutulmaz; tek süreç/tek işçi varsayılır."""

    def __init__(self, path: str | Path):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.RLock()
        self._owner_lock = self.path.with_suffix(self.path.suffix + ".lock").open("a")
        try:
            fcntl.flock(self._owner_lock.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            self._owner_lock.close()
            raise RuntimeError("AI alarm deposu başka bir süreç tarafından kullanılıyor") from None
        try:
            self._db = sqlite3.connect(str(self.path), check_same_thread=False, timeout=10)
        except Exception:
            self._owner_lock.close()
            raise
        with self._db:
            self._db.execute("PRAGMA journal_mode=WAL")
            self._db.execute("PRAGMA synchronous=FULL")
            self._db.execute("""CREATE TABLE IF NOT EXISTS jobs (
                id TEXT PRIMARY KEY, target TEXT NOT NULL, payload TEXT NOT NULL,
                state TEXT NOT NULL, result TEXT, created REAL NOT NULL,
                updated REAL NOT NULL, error TEXT
            )""")
            columns = {row[1] for row in self._db.execute("PRAGMA table_info(jobs)")}
            if "started" not in columns:
                self._db.execute("ALTER TABLE jobs ADD COLUMN started REAL")
            # Çalışırken süreç düşmüş olabilir. AI isteği yan etki değildir;
            # yeniden denenebilir. Teslim aşaması ise kendi outbox'ına idempotent
            # aktarımla yürütülmeli, bu tablo Telegram ACK'i sayılmamalıdır.
            self._db.execute("UPDATE jobs SET state='pending' WHERE state='running'")

    def submit(self, job_id: str, target: str, payload: Mapping[str, Any]) -> bool:
        if not job_id or not target:
            raise ValueError("İş kimliği ve hedef gerekli")
        data = json.dumps(payload, ensure_ascii=False, allow_nan=False)
        now = time.time()
        with self._lock, self._db:
            existing = self._db.execute("SELECT target FROM jobs WHERE id=?", (job_id,)).fetchone()
            if existing:
                if existing[0] != target:
                    raise ValueError("İş kimliği farklı hedefe taşınamaz")
                return False
            self._db.execute("INSERT INTO jobs (id,target,payload,state,result,created,updated,error) "
                             "VALUES (?, ?, ?, 'pending', NULL, ?, ?, NULL)",
                             (job_id, target, data, now, now))
            return True

    def claim(self) -> dict[str, Any] | None:
        with self._lock, self._db:
            row = self._db.execute("SELECT id,target,payload,created,started FROM jobs WHERE state='pending' "
                                   "ORDER BY created,id LIMIT 1").fetchone()
            if row is None:
                return None
            now = time.time()
            started = row[4] if row[4] is not None else now
            self._db.execute("UPDATE jobs SET state='running', started=?, updated=? "
                             "WHERE id=? AND state='pending'", (started, now, row[0]))
            return {"id": row[0], "target": row[1], "payload": json.loads(row[2]),
                    "created": row[3], "started": started}

    def ready(self, job_id: str, result: Mapping[str, Any], *, error: str | None = None) -> bool:
        body = json.dumps(result, ensure_ascii=False, allow_nan=False)
        with self._lock, self._db:
            cursor = self._db.execute("UPDATE jobs SET state='ready', result=?, error=?, updated=? "
                                      "WHERE id=? AND state='running'",
                                      (body, error, time.time(), job_id))
            return cursor.rowcount == 1

    def ready_jobs(self) -> list[dict[str, Any]]:
        with self._lock:
            rows = self._db.execute("SELECT id,target,payload,result,error FROM jobs WHERE state='ready' "
                                    "ORDER BY created,id").fetchall()
            return [{"id": r[0], "target": r[1], "payload": json.loads(r[2]),
                     "result": json.loads(r[3]), "error": r[4]} for r in rows]

    def complete(self, job_id: str) -> bool:
        with self._lock, self._db:
            cursor = self._db.execute("UPDATE jobs SET state='complete', updated=? "
                                      "WHERE id=? AND state='ready'", (time.time(), job_id))
            return cursor.rowcount == 1

    def counts(self) -> dict[str, int]:
        with self._lock:
            return dict(self._db.execute("SELECT state, COUNT(*) FROM jobs GROUP BY state").fetchall())

    def close(self) -> None:
        with self._lock:
            self._db.close()
            self._owner_lock.close()


class AlarmJobWorker:
    """AI işlemini taramadan ayır; geç sonucu düşür, fallback'i teslim ediciye bırak.

    `process` ağ çağrısı yapabilir. `handoff` yalnızca hedef outbox'ına güvenli
    ve idempotent kayıt yaptıysa True döndürmelidir. Bu sınıf Telegram'a doğrudan
    göndermez. Süre dolduğunda ağ iş parçacığı öldürülemez; geç sonucu yok sayılır.
    """

    def __init__(self, store, process, handoff, *, timeout=420, interval=1.0):
        self.store = store
        self.process = process
        self.handoff = handoff
        self.timeout = float(timeout)
        self.interval = float(interval)
        if self.timeout <= 0 or self.interval <= 0:
            raise ValueError("Süreler pozitif olmalı")
        self._stop = threading.Event()
        self._wake = threading.Event()
        self._thread = None
        self._active = None
        # Zaman aşımında bir HTTP iş parçacığı zorla öldürülemez. Bunları
        # sınırlı tutarken yeni işlerin tamamen durmasını önle.
        self._orphaned = []
        self._max_orphaned = 3

    def start(self):
        if self._thread and self._thread.is_alive():
            return
        self._stop.clear()
        self._thread = threading.Thread(target=self._run, name="ai-alarm-worker", daemon=True)
        self._thread.start()

    def wake(self):
        self._wake.set()

    def stop(self, timeout=5.0):
        self._stop.set()
        self._wake.set()
        if self._thread:
            self._thread.join(timeout)

    def _process(self, job):
        try:
            result = self.process(job)
            if not isinstance(result, Mapping):
                raise ValueError("AI iş sonucu nesne olmalı")
            if time.time() - job["started"] >= self.timeout:
                self.store.ready(job["id"], {}, error="timeout")
            else:
                self.store.ready(job["id"], result)
        except Exception as exc:  # noqa: BLE001 - alarm için düz kart yedeği
            self.store.ready(job["id"], {}, error=type(exc).__name__)
        finally:
            self._wake.set()

    def _run(self):
        import logging
        logger = logging.getLogger(__name__)
        while not self._stop.is_set():
            try:
                for job in self.store.ready_jobs():
                    try:
                        if self.handoff(job):
                            self.store.complete(job["id"])
                    except Exception as exc:  # noqa: BLE001 - kayıt yerinde kalır
                        logger.warning("AI alarmı teslim kuyruğuna aktarılamadı: %s", type(exc).__name__)
                self._orphaned = [thread for thread in self._orphaned if thread.is_alive()]
                if self._active:
                    job, thread = self._active
                    if not thread.is_alive():
                        self._active = None
                    elif time.time() - job["started"] >= self.timeout:
                        self.store.ready(job["id"], {}, error="timeout")
                        self._orphaned.append(thread)
                        self._active = None
                if (self._active is None and len(self._orphaned) < self._max_orphaned
                        and not self._stop.is_set()):
                    job = self.store.claim()
                    if job:
                        if time.time() - job["started"] >= self.timeout:
                            self.store.ready(job["id"], {}, error="timeout")
                        else:
                            thread = threading.Thread(target=self._process, args=(job,), daemon=True)
                            self._active = (job, thread)
                            thread.start()
            except Exception:  # noqa: BLE001 - depodaki işler kaybolmasın
                logger.exception("AI alarm işçisi hatası")
            self._wake.wait(self.interval)
            self._wake.clear()


def encode_frame(frame):
    """AI girdisini pickle kullanmadan sakla; kapanış indeksinin saat dilimini koru."""
    if frame is None:
        return None
    import pandas as pd
    if not isinstance(frame, pd.DataFrame) or not isinstance(frame.index, pd.DatetimeIndex):
        raise ValueError("AI için zaman indeksli veri çerçevesi gerekli")
    return {
        "frame": frame.to_json(orient="split", date_format="iso", date_unit="ns", double_precision=15),
        "source": str(frame.attrs.get("veri_kaynagi") or ""),
        "timezone": str(frame.index.tz) if frame.index.tz is not None else None,
    }


def decode_frame(snapshot):
    if snapshot is None:
        return None
    import io
    import pandas as pd
    if not isinstance(snapshot, dict) or not isinstance(snapshot.get("frame"), str):
        raise ValueError("Geçersiz AI veri çerçevesi")
    frame = pd.read_json(io.StringIO(snapshot["frame"]), orient="split", convert_dates=["index"])
    frame.index = pd.DatetimeIndex(pd.to_datetime(frame.index))
    if snapshot.get("timezone"):
        frame.index = frame.index.tz_convert(snapshot["timezone"])
    if snapshot.get("source"):
        frame.attrs["veri_kaynagi"] = snapshot["source"]
    return frame
