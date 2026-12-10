"""AI işi deposu: kalıcı geçişler, tekrar ve restart güvenliği."""
from concurrent.futures import ThreadPoolExecutor

import pytest

from ai_prompt.alarm_queue import AlarmJobStore


def _durum_bekle(store, job_id, durum, deneme=300, aralik=0.01):
    """İşçi kaydı güncelleyene kadar bekle; son durumu döndür.

    NEDEN: testlerdeki `Event` callback'in İÇİNDE set edilir; işçi kaydı hemen
    ardından günceller. `Event.wait()` döndüğünde depo hâlâ eski durumda olabilir
    (yüklü makinede yarış). 2026-12-04 tam paket koşusunda bu yarış
    `test_handoff_failure_remains_ready_for_retry` testini kırmızı yaptı.
    """
    import time as _time

    for _ in range(deneme):
        if store.get(job_id)["state"] == durum:
            return True
        _time.sleep(aralik)
    return False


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
        assert _durum_bekle(store, "a", "complete")
        assert store.counts().get("complete") == 1
        assert store.ready_jobs() == []
    finally:
        release.set()
        worker.stop()
        store.close()


def test_worker_yavas_teslim_bitmeden_yeniden_baslatilamaz(tmp_path):
    """Durdurulmuş ana döngü, hâlâ çalışan teslim döngüsünü çoğaltmamalı."""
    import threading
    from ai_prompt.alarm_queue import AlarmJobWorker

    store = AlarmJobStore(tmp_path / "jobs.sqlite")
    store.submit("a", "dm:1", {})
    assert store.claim()
    assert store.ready("a", {"text": "ok"})
    entered, release = threading.Event(), threading.Event()
    calls = []

    def handoff(job):
        calls.append(job["id"])
        entered.set()
        release.wait(5)
        return True

    worker = AlarmJobWorker(store, lambda job: {}, handoff, interval=0.01)
    worker.start()
    old_handoff = worker._handoff_thread
    try:
        assert entered.wait(2)
        assert worker.stop(0.05) is False
        worker._thread.join(2)
        assert not worker._thread.is_alive()
        assert old_handoff.is_alive()
        with pytest.raises(RuntimeError, match="teslim"):
            worker.start()
        assert worker._stop.is_set()
        release.set()
        assert worker.wait_stopped(3)
        assert store.get("a")["state"] == "complete"
        worker.start()  # Eski döngüler durduktan sonra tekrar kullanılabilir.
        assert worker.stop(3)
        assert calls == ["a"]
    finally:
        release.set()
        worker.stop(3)
        old_handoff.join(3)
        store.close()


def test_handoff_failure_remains_ready_for_retry(tmp_path):
    import threading
    import time
    from ai_prompt.alarm_queue import AlarmJobWorker

    store = AlarmJobStore(tmp_path / "jobs.sqlite")
    store.submit("a", "dm:1", {})
    tried, delivered = threading.Event(), threading.Event()
    calls = []
    def handoff(job):
        calls.append(job["id"])
        tried.set()
        if len(calls) >= 2:
            delivered.set()
            return True
        return False
    worker = AlarmJobWorker(store, lambda job: {"text": "ok"}, handoff, interval=0.01,
                            handoff_backoff=0.2)
    worker.start()
    try:
        assert tried.wait(2)
        # İş `ready` kalır; yalnız `next_try` ileri alınır, bu yüzden teslim
        # aktarımı hemen yeniden denenmez (sonsuz sıkı döngü olmaz).
        row = store.get("a")
        assert row["state"] == "ready"
        assert row["attempts"] == 1
        assert row["next_try"] > time.time() - 0.05
        assert store.ready_jobs() == []
        assert delivered.wait(3)
        assert calls == ["a", "a"]
        # `delivered` handoff içinde set edilir; kayıt hemen ardından tamamlanır.
        assert _durum_bekle(store, "a", "complete")
        assert store.counts().get("complete") == 1
    finally:
        worker.stop()
        store.close()


def test_dedup_key_tracks_only_unfinished_jobs(tmp_path):
    store = AlarmJobStore(tmp_path / "jobs.sqlite")
    assert not store.in_flight_dedup("")
    assert store.submit("a", "dm:1", {}, dedup_key="THYAO")
    assert store.in_flight_dedup("THYAO")
    assert not store.in_flight_dedup("ASELS")
    assert store.claim()["id"] == "a"
    assert store.in_flight_dedup("THYAO")
    assert store.ready("a", {"text": "ok"})
    assert store.in_flight_dedup("THYAO")
    assert store.complete("a")
    # Teslim edilmiş iş tekrar anahtarını meşgul etmez; yeni aday kuyruğa girebilir.
    assert not store.in_flight_dedup("THYAO")
    assert store.submit("b", "dm:1", {}, dedup_key="THYAO")
    assert store.in_flight_dedup("THYAO")
    store.close()


def test_review_state_is_visible_and_never_auto_completed(tmp_path):
    import threading
    from ai_prompt.alarm_queue import AlarmJobWorker

    store = AlarmJobStore(tmp_path / "jobs.sqlite")
    store.submit("a", "dm:1", {})
    seen = threading.Event()
    def handoff(job):
        seen.set()
        return "review"
    worker = AlarmJobWorker(store, lambda job: {"text": "ok"}, handoff, interval=0.01)
    worker.start()
    try:
        assert seen.wait(2)
        assert _durum_bekle(store, "a", "review")
        assert store.get("a")["state"] == "review"
        assert store.status()["inceleme"] == 1
        assert store.ready_jobs() == []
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


def test_senkron_yedek_alarm_butcesini_kullanir():
    """Kuyruk yoksa da varsayılan olarak yedi dakikalık bütçe uygulanır."""
    from datetime import datetime
    from types import SimpleNamespace

    import config
    from ai_prompt import build_from_local_cache
    from ai_prompt import service

    cut = config.ISTANBUL_TZ.localize(datetime(2026, 9, 25, 18, 5))
    paket = build_from_local_cache("BIMAS", as_of=cut, main_tf="4h", render_charts=False)
    cagrilar: list[dict] = []

    class _Router:
        providers = ("sahte",)

        def ask_bundle(self, bundle, **kwargs):
            cagrilar.append(kwargs)
            return {"ok": False, "parsed": None,
                    "result": SimpleNamespace(ok=False, text=None, attempts=())}

    def _calistir(**kwargs):
        sonuc = service._generate_ai_commentary_for_packet(paket, router=_Router(), **kwargs)
        assert sonuc["reason"] == "all_providers_failed"
        return cagrilar[-1]

    # Kuyruk (işçi) yolu: uzun bütçe.
    kuyruk_cagri = _calistir(source_kind="alarm")
    assert kuyruk_cagri["max_wall_seconds_per_provider"] == config.ai_alarm_saglayici_butce_sn()
    assert kuyruk_cagri["max_total_seconds"] == config.ai_alarm_toplam_butce_sn()
    assert kuyruk_cagri["read_timeout"] == config.ai_alarm_okuma_sn()

    # Senkron yedek: ayrı yapılandırılabilen bütçe.
    yedek_cagri = _calistir(source_kind="alarm", senkron_yedek=True)
    assert yedek_cagri["max_wall_seconds_per_provider"] == config.ai_alarm_senkron_saglayici_sn()
    assert yedek_cagri["max_total_seconds"] == config.ai_alarm_senkron_toplam_sn()
    assert yedek_cagri["read_timeout"] == config.ai_alarm_senkron_saglayici_sn()

    # Manuel `/ai` yolu etkilenmez.
    manuel_cagri = _calistir(source_kind="manual", senkron_yedek=True)
    assert manuel_cagri["max_wall_seconds_per_provider"] == config.ai_yorum_max_bekleme_sn()
    assert "max_total_seconds" not in manuel_cagri

    assert config.ai_alarm_toplam_butce_sn() >= 400
    assert config.ai_alarm_senkron_toplam_sn() == 420
    assert config.ai_alarm_senkron_saglayici_sn() == 420


def test_alarm_wrapper_180_sonra_cevap_verirse_gemini_cagrilmaz():
    from datetime import datetime

    import config
    from ai_prompt import AIClientRouter, build_from_local_cache, service
    from ai_prompt.client import AIAttemptRecord
    alarm_reply = (
        "🧠 BAĞLAM\nAna zaman dilimindeki olay kısa vadede destek buluyor; daha geniş yapı henüz aynı yöne dönmedi.\n\n"
        "⚠️ İZLENECEK\nÜst zaman dilimi teyidi olmadığı için bu hareketi geniş eğilim değişimi saymamak gerekir."
    )

    clock = [0.0]
    budgets = []

    class Provider:
        def __init__(self, name, text, elapsed):
            self.name, self.model, self.text, self.elapsed = name, "test", text, elapsed

        def ask(self, prompt, *, system, max_wall_seconds):
            budgets.append((self.name, max_wall_seconds))
            clock[0] += self.elapsed
            return self.text, AIAttemptRecord(
                provider=self.name, model=self.model, ok=bool(self.text),
                outcome="done" if self.text else "problem", http_status=200,
                wait_events=0, elapsed_s=self.elapsed, detail=None,
            )

    cut = config.ISTANBUL_TZ.localize(datetime(2026, 9, 25, 18, 5))
    packet = build_from_local_cache("BIMAS", as_of=cut, main_tf="4h", render_charts=False)
    router = AIClientRouter([Provider("api_wrapper", alarm_reply, 180),
                             Provider("gemini_free_1", alarm_reply, 0)],
                            clock=lambda: clock[0])
    result = service._generate_ai_commentary_for_packet(packet, router=router, source_kind="alarm")
    assert result["ok"] is True
    assert budgets == [("api_wrapper", 420.0)]


def test_alarm_wrapper_hizli_hata_verirse_gemini_kalan_sureyi_kullanir():
    from ai_prompt.client import AIClientRouter, AIAttemptRecord
    from test_ai_client import SAMPLE_COMMENTARY

    clock = [0.0]
    budgets = []

    class Provider:
        model = "test"
        def __init__(self, name, text):
            self.name, self.text = name, text

        def ask(self, prompt, *, system, max_wall_seconds):
            budgets.append((self.name, max_wall_seconds))
            clock[0] += 5
            return self.text, AIAttemptRecord(
                provider=self.name, model=self.model, ok=bool(self.text),
                outcome="done" if self.text else "problem", http_status=200,
                wait_events=0, elapsed_s=5, detail=None,
            )

    router = AIClientRouter([Provider("api_wrapper", None),
                             Provider("gemini_free_1", SAMPLE_COMMENTARY)],
                            clock=lambda: clock[0])
    result = router.ask_bundle({"user": "test"}, max_total_seconds=420,
                               max_wall_seconds_per_provider=420)
    assert result["ok"] is True
    assert budgets == [("api_wrapper", 420), ("gemini_free_1", 415)]


def test_sifir_yetim_siniri_normal_isi_engellemez_ama_yetimi_bekler(tmp_path):
    import threading
    from ai_prompt.alarm_queue import AlarmJobWorker

    store = AlarmJobStore(tmp_path / "jobs.sqlite")
    store.submit("a", "dm:1", {})
    store.submit("b", "dm:1", {})
    started, release, timed_out, second = (threading.Event() for _ in range(4))

    def process(job):
        if job["id"] == "a":
            started.set()
            release.wait(5)
        else:
            second.set()
        return {"text": job["id"]}

    def handoff(job):
        if job["id"] == "a" and job["error"] == "timeout":
            timed_out.set()
        return True

    worker = AlarmJobWorker(store, process, handoff, timeout=0.2, interval=0.01,
                            concurrency=1, max_orphans=0)
    worker.start()
    try:
        assert started.wait(3)  # yetim yokken ilk iş başlamalı
        assert timed_out.wait(3)
        assert not second.wait(0.1)  # çalışan geç sonuç varken yeni iş başlamaz
        release.set()
        assert second.wait(3)  # geç iş bitince kuyruk yeniden akar
        assert _durum_bekle(store, "b", "complete")
    finally:
        release.set()
        worker.stop()
        store.close()
