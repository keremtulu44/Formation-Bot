"""Yerel, yeniden başlatılabilir AI alarm işi deposu ve işçisi.

Bu modül Telegram'a GÖNDERMEZ ve canlı akışı kendiliğinden değiştirmez.
`process` AI çağrısını yürütür, `handoff` sonucu teslim katmanına (idempotent
outbox) devreder. İki kural kalıcıdır:

  * Kuyruğa alınamayan alarm için çağıran senkron AI/düz kart yedeğine döner;
    bu yol bekleyebilir ve Telegram teslimi yine ayrıca doğrulanmalıdır.
  * Telegram'ın kesin bir kez teslim garantisi yoktur; bu tablo Telegram ACK'i
    sayılmaz. Özel alarm outbox'ları belirsiz gönderimi incelemeye alır; normal
    formasyon DM kuyruğu başarısız/belirsiz istekleri yeniden deneyebilir.

SQLite dosyası geçici diskte duruyorsa redeploy kalıcılığı yoktur: bekleyen
işler yeni diskte bulunmaz. Kalıcı disk bağlanırsa yol ayarı ile oraya yazılır.
"""
from __future__ import annotations

import fcntl
import json
import logging
import math
import sqlite3
import threading
import time
from pathlib import Path
from typing import Any, Callable, Mapping

logger = logging.getLogger(__name__)

PENDING = "pending"
RUNNING = "running"
READY = "ready"
COMPLETE = "complete"
REVIEW = "review"
IN_FLIGHT = (PENDING, RUNNING, READY)

_COLUMNS = ("id", "target", "payload", "state", "result", "created", "updated",
            "error", "started", "kind", "attempts", "next_try", "dedup")


class QueueFull(RuntimeError):
    """Kuyruk derinliği dolu; çağıran senkron yedek yoluna dönebilir."""


class AlarmJobStore:
    """Tek süreç/çok iş parçacığı için SQLite iş deposu.

    Ağ işi sırasında veritabanı kilidi tutulmaz; her metot kendi kısa işleminde
    kapanır. Süreçler arası sahiplik `flock` ile korunur.
    """

    def __init__(self, path: str | Path, *, max_pending: int = 50,
                 retention_s: float = 86400.0, review_retention_s: float = 7 * 86400.0):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.max_pending = max(1, int(max_pending))
        self.retention_s = float(retention_s)
        self.review_retention_s = float(review_retention_s)
        self._lock = threading.RLock()
        self._owner_lock = self.path.with_suffix(self.path.suffix + ".lock").open("a")
        try:
            fcntl.flock(self._owner_lock.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            self._owner_lock.close()
            raise RuntimeError("AI alarm deposu başka bir süreç tarafından kullanılıyor") from None
        self._db: sqlite3.Connection | None = None
        try:
            self._db = sqlite3.connect(str(self.path), check_same_thread=False, timeout=10)
            with self._db:
                self._db.execute("PRAGMA journal_mode=WAL")
                self._db.execute("PRAGMA synchronous=FULL")
                self._db.execute(
                    """CREATE TABLE IF NOT EXISTS jobs (
                        id TEXT PRIMARY KEY, target TEXT NOT NULL, payload TEXT NOT NULL,
                        state TEXT NOT NULL, result TEXT, created REAL NOT NULL,
                        updated REAL NOT NULL, error TEXT, started REAL,
                        kind TEXT NOT NULL DEFAULT '', attempts INTEGER NOT NULL DEFAULT 0,
                        next_try REAL, dedup TEXT NOT NULL DEFAULT ''
                    )"""
                )
                columns = {row[1] for row in self._db.execute("PRAGMA table_info(jobs)")}
                for name, ddl in (("started", "REAL"), ("kind", "TEXT NOT NULL DEFAULT ''"),
                                  ("attempts", "INTEGER NOT NULL DEFAULT 0"), ("next_try", "REAL"),
                                  ("dedup", "TEXT NOT NULL DEFAULT ''")):
                    if name not in columns:
                        self._db.execute(f"ALTER TABLE jobs ADD COLUMN {name} {ddl}")
                self._db.execute("CREATE INDEX IF NOT EXISTS idx_jobs_state ON jobs(state)")
                self._db.execute("CREATE INDEX IF NOT EXISTS idx_jobs_dedup ON jobs(dedup, state)")
                # Çalışırken süreç düşmüş olabilir. AI isteği yan etki değildir;
                # yeniden denenebilir. `started` korunur: kalan bütçe yeniden
                # başlatmada da aynıdır, süresi dolmuş iş AI çalıştırılmadan
                # düz karta döner. Teslim aşaması kendi outbox'ına idempotent
                # aktarımla yürür; bu tablo Telegram ACK'i sayılmaz.
                self._db.execute("UPDATE jobs SET state='pending', updated=? WHERE state='running'",
                                 (time.time(),))
        except Exception:
            if self._db is not None:
                from contextlib import suppress
                with suppress(Exception):
                    self._db.close()
                self._db = None
            self._owner_lock.close()
            raise

    # --- yazma ---------------------------------------------------------------

    def submit(self, job_id: str, target: str, payload: Mapping[str, Any], *, kind: str = "",
               dedup_key: str = "") -> bool:
        """İşi kaydet. Aynı kimlik varsa False döner (tekrar değil, sahiplik)."""
        if not job_id or not target:
            raise ValueError("İş kimliği ve hedef gerekli")
        data = json.dumps(payload, ensure_ascii=False, allow_nan=False)
        now = time.time()
        with self._lock:
            self._prune(now)
            existing = self._db.execute("SELECT target FROM jobs WHERE id=?", (job_id,)).fetchone()
            if existing:
                if existing[0] != target:
                    raise ValueError("İş kimliği farklı hedefe taşınamaz")
                return False
            depth = self._db.execute(
                "SELECT COUNT(*) FROM jobs WHERE state IN ('pending','running','ready')"
            ).fetchone()[0]
            if depth >= self.max_pending:
                raise QueueFull(f"AI alarm kuyruğu dolu ({self.max_pending})")
            with self._db:
                self._db.execute(
                    "INSERT INTO jobs (id,target,payload,state,result,created,updated,error,"
                    "started,kind,attempts,next_try,dedup) "
                    "VALUES (?,?,?,'pending',NULL,?,?,NULL,NULL,?,0,NULL,?)",
                    (job_id, target, data, now, now, str(kind or ""), str(dedup_key or "")),
                )
            return True

    def claim(self) -> dict[str, Any] | None:
        with self._lock:
            row = self._db.execute(
                "SELECT id,target,payload,created,started,kind FROM jobs WHERE state='pending' "
                "ORDER BY created,id LIMIT 1"
            ).fetchone()
            if row is None:
                return None
            now = time.time()
            started = row[4] if row[4] is not None else now
            with self._db:
                cursor = self._db.execute(
                    "UPDATE jobs SET state='running', started=?, updated=? WHERE id=? AND state='pending'",
                    (started, now, row[0]),
                )
            if cursor.rowcount != 1:
                return None
            return {"id": row[0], "target": row[1], "payload": json.loads(row[2]),
                    "created": row[3], "started": started, "kind": row[5]}

    def ready(self, job_id: str, result: Mapping[str, Any] | None = None, *,
              error: str | None = None) -> bool:
        """Çalışan işi teslime hazır yap. Yalnız `running` durumundan geçer."""
        body = json.dumps({} if error else (result or {}), ensure_ascii=False, allow_nan=False)
        with self._lock, self._db:
            cursor = self._db.execute(
                "UPDATE jobs SET state='ready', result=?, error=?, updated=?, next_try=NULL "
                "WHERE id=? AND state='running'",
                (body, error, time.time(), job_id),
            )
            return cursor.rowcount == 1

    def complete(self, job_id: str) -> bool:
        with self._lock, self._db:
            cursor = self._db.execute(
                "UPDATE jobs SET state='complete', updated=? WHERE id=? AND state='ready'",
                (time.time(), job_id),
            )
            return cursor.rowcount == 1

    def defer(self, job_id: str, *, seconds: float) -> bool:
        """Teslim aktarımı başarısız; iş `ready` kalır, daha sonra yeniden denenir."""
        with self._lock, self._db:
            cursor = self._db.execute(
                "UPDATE jobs SET attempts=attempts+1, next_try=?, updated=? "
                "WHERE id=? AND state='ready'",
                (time.time() + max(0.0, float(seconds)), time.time(), job_id),
            )
            return cursor.rowcount == 1

    def review(self, job_id: str, error: str) -> bool:
        """Teslim edilemez (hedef değişti vb.); otomatik gönderim yok, görünür kalır."""
        with self._lock, self._db:
            cursor = self._db.execute(
                "UPDATE jobs SET state='review', error=?, updated=?, next_try=NULL "
                "WHERE id=? AND state='ready'",
                (str(error)[:200], time.time(), job_id),
            )
            return cursor.rowcount == 1

    def expire_stale_pending(self, max_wait_s: float, now: float | None = None) -> int:
        """Sırasını fazla bekleyen işleri AI çalıştırmadan düz karta çevirir."""
        if max_wait_s <= 0:
            return 0
        moment = time.time() if now is None else now
        with self._lock, self._db:
            cursor = self._db.execute(
                "UPDATE jobs SET state='ready', result='{}', error='queue_timeout', updated=?, next_try=NULL "
                "WHERE state='pending' AND created <= ?",
                (moment, moment - float(max_wait_s)),
            )
            return int(cursor.rowcount)

    # --- okuma ---------------------------------------------------------------

    def ready_jobs(self, limit: int | None = None) -> list[dict[str, Any]]:
        now = time.time()
        sql = ("SELECT id,target,payload,result,error,created,kind,attempts FROM jobs "
               "WHERE state='ready' AND (next_try IS NULL OR next_try <= ?) ORDER BY created,id")
        params: tuple[Any, ...] = (now,)
        if limit is not None:
            sql += " LIMIT ?"
            params = (now, max(1, int(limit)))
        with self._lock:
            rows = self._db.execute(sql, params).fetchall()
        return [{"id": r[0], "target": r[1], "payload": json.loads(r[2]),
                 "result": json.loads(r[3]) if r[3] else {}, "error": r[4],
                 "created": r[5], "kind": r[6], "attempts": int(r[7] or 0)} for r in rows]

    def get(self, job_id: str) -> dict[str, Any] | None:
        with self._lock:
            row = self._db.execute(
                "SELECT id,target,state,result,error,created,updated,started,kind,attempts,next_try "
                "FROM jobs WHERE id=?", (job_id,)).fetchone()
        if row is None:
            return None
        return {"id": row[0], "target": row[1], "state": row[2],
                "result": json.loads(row[3]) if row[3] else None, "error": row[4],
                "created": row[5], "updated": row[6], "started": row[7], "kind": row[8],
                "attempts": int(row[9] or 0), "next_try": row[10]}

    def in_flight(self, job_id: str) -> bool:
        with self._lock:
            row = self._db.execute(
                "SELECT 1 FROM jobs WHERE id=? AND state IN ('pending','running','ready')",
                (job_id,)).fetchone()
        return row is not None

    def in_flight_dedup(self, dedup_key: str) -> bool:
        """Bu tekrar anahtarına sahip bekleyen/çalışan bir iş var mı?

        Stabil ve teknik tetikleme kendi cooldown state'ini teslimde yazar; bu
        süre içinde aynı sembol/TF için yeni aday üretilmesini engeller.
        """
        if not dedup_key:
            return False
        with self._lock:
            row = self._db.execute(
                "SELECT 1 FROM jobs WHERE dedup=? AND state IN ('pending','running','ready') LIMIT 1",
                (str(dedup_key),)).fetchone()
        return row is not None

    def in_flight_ids(self, prefix: str = "") -> list[str]:
        """Henüz teslim edilmemiş (bekleyen/çalışan/teslim sırası) iş kimlikleri."""
        with self._lock:
            rows = self._db.execute(
                "SELECT id FROM jobs WHERE state IN ('pending','running','ready')").fetchall()
        return [str(r[0]) for r in rows if not prefix or str(r[0]).startswith(prefix)]

    def counts(self) -> dict[str, int]:
        with self._lock:
            return dict(self._db.execute("SELECT state, COUNT(*) FROM jobs GROUP BY state").fetchall())

    def status(self) -> dict[str, Any]:
        now = time.time()
        with self._lock:
            counts = dict(self._db.execute("SELECT state, COUNT(*) FROM jobs GROUP BY state").fetchall())
            oldest = self._db.execute(
                "SELECT MIN(created) FROM jobs WHERE state IN ('pending','ready')").fetchone()[0]
        return {
            "yol": str(self.path),
            "durumlar": counts,
            "bekleyen": int(counts.get(PENDING, 0)),
            "calisan": int(counts.get(RUNNING, 0)),
            "teslim_bekleyen": int(counts.get(READY, 0)),
            "tamamlanan": int(counts.get(COMPLETE, 0)),
            "inceleme": int(counts.get(REVIEW, 0)),
            "en_eski_bekleyen_yas_sn": None if oldest is None else int(max(0.0, now - float(oldest))),
            "derinlik_siniri": self.max_pending,
        }

    def close(self) -> None:
        with self._lock:
            self._db.close()
            self._owner_lock.close()

    def _prune(self, now: float) -> None:
        with self._db:
            self._db.execute("DELETE FROM jobs WHERE state='complete' AND updated < ?",
                             (now - self.retention_s,))
            self._db.execute("DELETE FROM jobs WHERE state='review' AND updated < ?",
                             (now - self.review_retention_s,))


class AlarmJobWorker:
    """AI işlemini taramadan ayır; geç sonucu düşür, teslimi `handoff`a bırak.

    `process` ağ çağrısı yapabilir ve `timeout` süresinden önce dönmelidir.
    `handoff` yalnızca hedef outbox'ına güvenli ve idempotent kayıt yaptıysa
    "complete" döndürmelidir; "retry" işi `ready` bırakır, "review" teslim
    edilemeyeceğini bildirir. Bu sınıf Telegram'a doğrudan göndermez. Süre
    dolduğunda ağ iş parçacığı öldürülemez; geç sonucu yok sayılır.
    """

    def __init__(self, store: AlarmJobStore, process: Callable[[dict], Mapping[str, Any]],
                 handoff: Callable[[dict], Any], *, timeout: float = 450.0, interval: float = 1.0,
                 concurrency: int = 3, max_orphans: int = 3, max_wait: float = 600.0,
                 handoff_backoff: float = 15.0):
        self.store = store
        self.process = process
        self.handoff = handoff
        self.timeout = float(timeout)
        self.interval = float(interval)
        self.concurrency = max(1, int(concurrency))
        self.max_orphans = max(0, int(max_orphans))
        self.max_wait = float(max_wait)
        self.handoff_backoff = float(handoff_backoff)
        if self.timeout <= 0 or self.interval <= 0 or self.handoff_backoff < 0:
            raise ValueError("Süreler pozitif olmalı")
        self._stop = threading.Event()
        self._wake = threading.Event()
        self._lifecycle_lock = threading.Lock()
        self._thread: threading.Thread | None = None
        self._handoff_thread: threading.Thread | None = None
        self._lock = threading.Lock()
        self._active: list[tuple[dict, threading.Thread]] = []
        # Zaman aşımında bir HTTP iş parçacığı zorla öldürülemez. Bunları
        # sınırlı tutarken yeni işlerin tamamen durmasını önle.
        self._orphaned: list[threading.Thread] = []
        self._counters: dict[str, int] = {
            "baslatilan": 0, "ai_basarili": 0, "ai_hata": 0, "zaman_asimi": 0,
            "kuyruk_bekleme_asimi": 0, "gec_sonuc_dustu": 0, "teslim_tamam": 0,
            "teslim_ertelendi": 0, "teslim_inceleme": 0, "depo_hatasi": 0,
        }

    def start(self) -> None:
        with self._lifecycle_lock:
            ana_canli = bool(self._thread and self._thread.is_alive())
            teslim_canli = bool(self._handoff_thread and self._handoff_thread.is_alive())
            if ana_canli or teslim_canli:
                if ana_canli and teslim_canli and not self._stop.is_set():
                    return
                # Önceki handoff hâlâ ağda olabilir. Stop bayrağını silip yeni
                # döngü açmak aynı hazır işi iki kez teslime sokabilir.
                raise RuntimeError("Önceki AI alarm işçisi veya teslim döngüsü henüz durmadı")
            self._stop.clear()
            self._thread = threading.Thread(target=self._run, name="ai-alarm-worker", daemon=True)
            self._handoff_thread = threading.Thread(target=self._run_handoff, name="ai-alarm-handoff",
                                                    daemon=True)
            self._thread.start()
            self._handoff_thread.start()

    def wake(self) -> None:
        self._wake.set()

    def stop(self, timeout: float = 5.0) -> bool:
        """Yeni işi durdur; süre içinde döngüler bittiyse True döndür.

        Başlamış bir teslim ağ çağrısı iptal edilemez. False durumunda depoyu
        kapatıp sahiplik kilidini bırakmak başka bir işçinin aynı işi yeniden
        teslim etmesine yol açabilir; çağıran `wait_stopped` sonrasını beklemeli.
        AI işlem thread'leri teslim yapmaz ve bu beklemeye dahil değildir.
        """
        with self._lifecycle_lock:
            self._stop.set()
            self._wake.set()
            return self.wait_stopped(timeout)

    def wait_stopped(self, timeout: float | None = None) -> bool:
        """İşçi ve teslim döngülerinin bitişini bekle (None = sınırsız)."""
        deadline = None if timeout is None else time.monotonic() + max(0.0, float(timeout))
        threads = (self._thread, self._handoff_thread)
        for thread in threads:
            if thread is not None and thread.is_alive() and thread is not threading.current_thread():
                remaining = None if deadline is None else max(0.0, deadline - time.monotonic())
                thread.join(remaining)
        return all(thread is None or not thread.is_alive() for thread in threads)

    def idle(self) -> bool:
        with self._lock:
            return not self._active

    def _count(self, name: str, amount: int = 1) -> None:
        with self._lock:
            self._counters[name] = self._counters.get(name, 0) + amount

    def status(self) -> dict[str, Any]:
        with self._lock:
            active = len(self._active)
            orphans = len(self._orphaned)
            counters = dict(self._counters)
        return {
            "calisiyor": bool(self._thread and self._thread.is_alive()),
            "teslim_calisiyor": bool(self._handoff_thread and self._handoff_thread.is_alive()),
            "eszamanli": self.concurrency,
            "aktif_is": active,
            "yetim_is": orphans,
            "is_butcesi_sn": int(self.timeout),
            "kuyruk_bekleme_siniri_sn": int(self.max_wait),
            "sayaclar": counters,
            "depo": self.store.status(),
        }

    # --- AI iş parçacığı ------------------------------------------------------

    def _process(self, job: dict) -> None:
        try:
            result = self.process(job)
            if not isinstance(result, Mapping):
                raise ValueError("AI iş sonucu nesne olmalı")
            if time.time() - job["started"] >= self.timeout:
                written = self.store.ready(job["id"], {}, error="timeout")
                self._count("zaman_asimi" if written else "gec_sonuc_dustu")
            else:
                written = self.store.ready(job["id"], result)
                self._count("ai_basarili" if written else "gec_sonuc_dustu")
        except Exception as exc:  # noqa: BLE001 - alarm için düz kart yedeği
            try:
                written = self.store.ready(job["id"], {}, error=type(exc).__name__)
            except Exception:  # noqa: BLE001 - depo kapanmış olabilir
                self._count("depo_hatasi")
            else:
                self._count("ai_hata" if written else "gec_sonuc_dustu")
        finally:
            self._wake.set()

    def _run(self) -> None:
        while not self._stop.is_set():
            try:
                expired = self.store.expire_stale_pending(self.max_wait)
                if expired:
                    self._count("kuyruk_bekleme_asimi", expired)
                    logger.warning("AI alarm kuyruğunda %d iş bekleme sınırını aştı; düz kart teslime hazırlanacak",
                                   expired)
                self._reap_and_enforce()
                self._fill_slots()
            except Exception:  # noqa: BLE001 - depodaki işler kaybolmasın
                self._count("depo_hatasi")
                logger.exception("AI alarm işçisi hatası")
            self._wake.wait(self.interval)
            self._wake.clear()

    def _reap_and_enforce(self) -> None:
        now = time.time()
        with self._lock:
            active = list(self._active)
        still: list[tuple[dict, threading.Thread]] = []
        for job, thread in active:
            if not thread.is_alive():
                continue  # `_process` sonucu zaten yazdı
            if now - job["started"] >= self.timeout:
                try:
                    moved = self.store.ready(job["id"], {}, error="timeout")
                except Exception:  # noqa: BLE001
                    self._count("depo_hatasi")
                    still.append((job, thread))
                    continue
                if moved:
                    self._count("zaman_asimi")
                    logger.warning("AI alarm işi süre bütçesini aştı (%s); düz kart teslime hazırlanıyor", job["id"])
                if thread.is_alive():
                    with self._lock:
                        self._orphaned.append(thread)
                continue
            still.append((job, thread))
        with self._lock:
            self._active = still
            self._orphaned = [thread for thread in self._orphaned if thread.is_alive()]

    def _fill_slots(self) -> None:
        while not self._stop.is_set():
            with self._lock:
                capacity = self.concurrency - len(self._active)
                # 0, yeni işleri tümden durdurmak değil: yetim varken bekle.
                orphans_ok = len(self._orphaned) < max(1, self.max_orphans)
            if capacity <= 0 or not orphans_ok:
                return
            job = self.store.claim()
            if job is None:
                return
            if time.time() - job["started"] >= self.timeout:
                # Yeniden başlatmadan kalan işin bütçesi dolmuş: AI çalıştırılmaz.
                self.store.ready(job["id"], {}, error="timeout")
                self._count("zaman_asimi")
                continue
            thread = threading.Thread(target=self._process, args=(job,),
                                      name=f"ai-alarm-{str(job['id'])[:12]}", daemon=True)
            with self._lock:
                self._active.append((job, thread))
            self._count("baslatilan")
            thread.start()

    # --- teslim iş parçacığı --------------------------------------------------

    def _run_handoff(self) -> None:
        while not self._stop.is_set():
            try:
                for job in self.store.ready_jobs():
                    if self._stop.is_set():
                        break
                    try:
                        outcome = self.handoff(job)
                    except Exception as exc:  # noqa: BLE001 - kayıt yerinde kalır
                        self._count("teslim_ertelendi")
                        logger.warning("AI alarmı teslim kuyruğuna aktarılamadı (%s): %s",
                                       job["id"], type(exc).__name__)
                        self.store.defer(job["id"], seconds=self.handoff_backoff)
                        continue
                    if outcome is True or outcome == "complete":
                        if self.store.complete(job["id"]):
                            self._count("teslim_tamam")
                    elif outcome == "review":
                        if self.store.review(job["id"], "teslim_edilemedi"):
                            self._count("teslim_inceleme")
                    else:
                        self._count("teslim_ertelendi")
                        self.store.defer(job["id"], seconds=self.handoff_backoff)
            except Exception:  # noqa: BLE001 - depodaki işler kaybolmasın
                self._count("depo_hatasi")
                logger.exception("AI alarm teslim döngüsü hatası")
            self._wake.wait(self.interval)
            self._wake.clear()


def encode_frame(frame):
    """AI girdi çerçevesini pickle kullanmadan sakla; tip, saat dilimi ve attrs korunur."""
    if frame is None:
        return None
    import pandas as pd

    if not isinstance(frame, pd.DataFrame) or not isinstance(frame.index, pd.DatetimeIndex):
        raise ValueError("AI için zaman indeksli veri çerçevesi gerekli")
    columns = [str(col) for col in frame.columns]
    if len(set(columns)) != len(columns):
        raise ValueError("AI veri çerçevesinde yinelenen sütun adı olamaz")
    index = pd.DatetimeIndex(frame.index)
    if index.isna().any():
        raise ValueError("AI veri çerçevesi indeksinde boş zaman olamaz")
    data: dict[str, list[Any]] = {}
    dtypes: dict[str, str] = {}
    for name, original in zip(columns, frame.columns):
        values = frame[original].tolist()
        data[name] = [None if isinstance(v, float) and math.isnan(v) else v for v in values]
        dtypes[name] = str(frame[original].dtype)
    attrs = json.loads(json.dumps(dict(frame.attrs or {}), default=str)) if frame.attrs else {}
    return {
        "surum": 2,
        "index": [stamp.isoformat() for stamp in index],
        "index_tz": str(index.tz) if index.tz is not None else None,
        "index_name": None if index.name is None else str(index.name),
        "columns": columns,
        "dtypes": dtypes,
        "data": data,
        "attrs": attrs,
    }


def decode_frame(snapshot):
    if snapshot is None:
        return None
    import pandas as pd

    if (not isinstance(snapshot, dict) or not isinstance(snapshot.get("index"), list)
            or not isinstance(snapshot.get("columns"), list)
            or not isinstance(snapshot.get("data"), dict)):
        raise ValueError("Geçersiz AI veri çerçevesi")
    index = pd.DatetimeIndex(pd.to_datetime(snapshot["index"], utc=True))
    tz = snapshot.get("index_tz")
    index = index.tz_convert(tz) if tz else index.tz_localize(None)
    series_map: dict[str, Any] = {}
    dtypes = snapshot.get("dtypes") or {}
    for name in (str(col) for col in snapshot["columns"]):
        values = snapshot["data"].get(name)
        if not isinstance(values, list) or len(values) != len(index):
            raise ValueError("AI veri çerçevesi sütun uzunluğu indeksle uyuşmuyor")
        series = pd.Series(values, index=index, name=name)
        dtype = dtypes.get(name)
        if dtype:
            try:
                series = series.astype(dtype)
            except (TypeError, ValueError):
                pass  # NaN içeren tam sayı sütunu float kalır
        series_map[name] = series
    frame = pd.DataFrame(series_map, index=index)
    frame.index.name = snapshot.get("index_name")
    attrs = snapshot.get("attrs")
    if isinstance(attrs, dict):
        frame.attrs.update(attrs)
    return frame
