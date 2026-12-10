"""AI alarm kuyruğu canlı akış testleri (Telegram'a gerçek istek gitmez).

Kapsam: yerel kuyruğa alma, yeniden başlatma, süre aşımı, geç AI yanıtı,
eşzamanlı işler, tekrarlar, hedef değişimi, hata sonrası düz kart ve teslim
durumlarının görünürlüğü. Normal DM teslim kuyruğunun ayrı retry davranışı da sınanır.
"""
from __future__ import annotations

import json
import threading
import time
from types import SimpleNamespace

import pandas as pd
import pytest
import requests

import config
import main as main_mod
from ai_prompt import service as ai_service
from bot import ai_alarm_bridge as bridge
from bot.domain_alarm_service import DomainAlarmCandidate, dispatch_domain_alarm_candidates
from bot.stabil_service import StabilAlarmCandidate, dispatch_stabil_scan_candidates
from notifier import TelegramNotifier


def _bekle(kosul, sn: float = 10.0) -> bool:
    son = time.monotonic() + sn
    while time.monotonic() < son:
        if kosul():
            return True
        time.sleep(0.02)
    return False


def _cerceve() -> pd.DataFrame:
    idx = pd.date_range("2026-09-01 10:00", periods=120, freq="h", tz="Europe/Istanbul")
    kapanis = pd.Series(range(120), index=idx, dtype=float) + 100.0
    return pd.DataFrame({"Open": kapanis, "High": kapanis + 1, "Low": kapanis - 1,
                         "Close": kapanis, "Volume": 1000.0}, index=idx)


def _ai_metni(sembol: str) -> str:
    """v3 kartı: 🧭 KARAR / 📊 KANIT / 📌 Eşikler; maddeler `• ` ile."""
    return (f"🤖 {sembol} · 4 saat · Simetrik Üçgen (Kırılım Teyitli)\n\n"
            "🧭 KARAR\n415,00 direnci kırıldı ↑, kapanış 416,20 ile üstünde; kırılım teyitli.\n\n"
            "📊 KANIT\n• Yapı: 1s ve 2s yukarı.\n• Hacim: 4s 2,05× — teyit hacimli.\n"
            "• Bölge: kapanış +OB 410,00 üstünde, bölge destek.\n\n"
            "📌 Eşikler\n• Bozulma: 4s kapanış 415,00 altı — kırılım geçersiz.")


def _alarm(sembol: str = "BIMAS", fid: str = "F-1") -> dict:
    simdi = pd.Timestamp.now(tz="Europe/Istanbul")
    return {
        "stock_name": sembol,
        "timeframe": "4h",
        "pattern_name": "Simetrik Üçgen",
        "state": "KIRILIM_TEYITLI",
        "formation_id": fid,
        "confidence_score": 92.0,
        "critical_price_level": 415.0,
        "candle_close_price": 421.5,
        "close_price": 421.5,
        "break_price": 415.0,
        "break_dir": 1,
        "break_strength": 0.9,
        "upper_now": 415.0,
        "lower_now": 402.0,
        "upper_touches": 3,
        "lower_touches": 3,
        "age_bars": 28,
        "retest_seen": True,
        "mtf_destek": True,
        "mtf_uyum": "uyumlu",
        "mtf_kontrol_edildi": True,
        "mtf_yon_biliniyor": True,
        "bant_mesafe_atr": 0.4,
        "bar_metni": "bugün 14:00–18:00",
        "timestamp": simdi - pd.Timedelta(hours=4),
        "bar_time": simdi - pd.Timedelta(hours=4),
        "bar_kapanis": simdi.isoformat(),
        "bar_kapandi": True,
    }


def _stabil_candi(sembol: str = "BIMAS") -> StabilAlarmCandidate:
    davranis = SimpleNamespace(
        reclaim_kind="intrabar_sweep_reclaim", rank_score=9.5, support_level=390.0,
        close_price=421.5, dist_atr=0.8, touch_count=3, unchanged_days=12,
        reclaim_bars_ago=0, momentum_kind=None, vol_ratio=1.6,
    )
    return StabilAlarmCandidate(
        symbol=sembol, bar_open_ts="2026-09-25T14:00:00+03:00",
        bar_close_ts="2026-09-25T18:00:00+03:00", bar_label="25 Eyl 14:00–18:00",
        close_price=421.5, support_level=390.0, behavior=davranis,
        card_lines=("Stabil destek üstünde",),
    )


def _domain_candi(bar_open: str = "2026-09-25T14:00:00+03:00",
                  bar_close: str = "2026-09-25T18:00:00+03:00",
                  bar_index: int = 100) -> DomainAlarmCandidate:
    return DomainAlarmCandidate(
        symbol="BIMAS", timeframe="4h", bar_open=bar_open, bar_close=bar_close,
        bar_label="25 Eyl 14:00–18:00", bar_index=bar_index, close_price=421.5,
        support_level=390.0, dist_atr=0.8, relation="destek üstünde",
        reasons=("BOS ↑",), volume_rvol=1.4, volume_tier=None, volume_source="OK",
        data_quality="OK", card_lines=("Stabil destek üstünde",), rank_score=7.5,
    )


class _DummyNotifier:
    """Stabil/domain yolları için minimal hedef (yalnız doğrudan gönderim)."""

    enabled = True
    public_enabled = True

    def __init__(self):
        self.dm: list[str] = []
        self.pub: list[str] = []

    def send_text(self, text):
        self.dm.append(text)
        return True, "ok"

    def send_to_public(self, text):
        self.pub.append(text)
        return True


def _notifier(monkeypatch) -> TelegramNotifier:
    monkeypatch.setenv("TELEGRAM_BOT_TOKEN", "123456789:AAtestTokenForUnitTests000000000000")
    monkeypatch.setenv("TELEGRAM_CHAT_ID", "1001")
    monkeypatch.setenv("TELEGRAM_GROUP_ID", "-100999")
    n = TelegramNotifier()
    n.public_min_aralik_sn = 0
    return n


def _ai_ayarla(monkeypatch, *, bekle: threading.Event | None = None,
               hata: Exception | None = None, sayac: list | None = None) -> None:
    def _enrich(alert_data, *, df_1h, df_1d=None, as_of=None, router=None, kap_arsiv_yolu=None):
        if sayac is not None:
            sayac.append(alert_data.get("stock_name"))
        if bekle is not None:
            bekle.wait(20)
        if hata is not None:
            raise hata
        alert_data["ai_yorum_durum"] = "ok"
        alert_data["ai_yorum_mesaji"] = _ai_metni(str(alert_data.get("stock_name")))
        alert_data["ai_yorum_saglayici"] = "test"
        return True

    def _replacement(**kwargs):
        if sayac is not None:
            sayac.append(kwargs.get("symbol"))
        if bekle is not None:
            bekle.wait(20)
        if hata is not None:
            raise hata
        return _ai_metni(str(kwargs.get("symbol")))

    monkeypatch.setattr(ai_service, "enrich_alarm_with_ai", _enrich)
    monkeypatch.setattr(ai_service, "build_ai_replacement_text_for_signal", _replacement)


def _kuyruga_al(notifier, alert: dict, cerceve, *, senkron_public: bool = False,
                dm_engel: bool = False, as_of=None) -> dict:
    """Tarama kancasını taklit et: önce kuyruk, olmazsa düz kart yolu."""
    sonuc: dict = {}

    def _kanca(payload):
        sonuc["kuyrukta"] = bridge.formasyon_alarmi_kuyruga_al(
            payload, df_1h=cerceve, df_1d=None,
            as_of=as_of or pd.Timestamp.now(tz="Europe/Istanbul"), notifier=notifier,
            dm_gerekli=True, public_gerekli=True, dm_engel=dm_engel,
        )
        if not sonuc["kuyrukta"] and senkron_public:
            notifier.public_kuyruk(payload)

    sonuc["gonderildi"] = notifier.send_with_prepare(alert, before_send=_kanca)
    if senkron_public and not sonuc["kuyrukta"]:
        notifier.public_bosalt()  # tarama turu sonu bülten gönderimi
    return sonuc


@pytest.fixture
def telegram(monkeypatch):
    cagrilar: list[dict] = []

    class _Yanit:
        status_code = 200
        text = '{"ok":true}'

        def json(self):
            return {"ok": True}

    def _post(url, json=None, timeout=None, **kwargs):
        govde = json or {}
        cagrilar.append({"chat_id": str(govde.get("chat_id")), "text": str(govde.get("text", ""))})
        return _Yanit()

    monkeypatch.setattr(requests, "post", _post)
    return cagrilar


@pytest.fixture
def kuyruk(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "AI_ALARM_KUYRUK_AKTIF", True)
    monkeypatch.setattr(config, "AI_ALARM_KUYRUK_DIZINI", str(tmp_path / "ai-kuyruk"))
    monkeypatch.setattr(config, "AI_ALARM_ESZAMANLI", 3)
    monkeypatch.setattr(config, "AI_ALARM_KUYRUK_BEKLEME_SN", 600)
    monkeypatch.setattr(config, "AI_ALARM_KUYRUK_DERINLIK", 50)
    monkeypatch.setattr(config, "AI_ALARM_TESLIM_TEKRAR_SN", 1)
    monkeypatch.setattr(config, "ai_alarm_is_butce_sn", lambda: 30.0)
    bridge.durdur()
    with bridge._KILIT:
        for ad in list(bridge._SAYACLAR):
            bridge._SAYACLAR[ad] = 0
    yield bridge
    bridge.durdur()


@pytest.mark.parametrize("handoff_sonucu,beklenen", [
    ("complete", "complete"), ("retry", "ready"), ("review", "review"),
])
def test_kapanis_devam_eden_teslimin_depo_kilidini_erken_birakmaz(
        kuyruk, tmp_path, monkeypatch, handoff_sonucu, beklenen):
    """Yavaş Telegram teslimi sürerken aynı dosyadan ikinci işçi başlatılamaz."""
    from ai_prompt.alarm_queue import AlarmJobStore, AlarmJobWorker

    path = tmp_path / "handoff.sqlite"
    store = AlarmJobStore(path)
    assert store.submit("a", "dm:1", {})
    assert store.claim()["id"] == "a"
    assert store.ready("a", {"text": "ok"})
    basladi, birak = threading.Event(), threading.Event()

    def handoff(_job):
        basladi.set()
        birak.wait(5)
        return handoff_sonucu

    worker = AlarmJobWorker(store, lambda _job: {}, handoff, interval=0.01)
    worker.start()
    monkeypatch.setattr(bridge, "_RUNTIME", bridge._Runtime(store, worker, _DummyNotifier()))
    original_stop = worker.stop
    monkeypatch.setattr(worker, "stop", lambda _timeout: original_stop(0.05))
    try:
        assert basladi.wait(2)
        bridge.durdur()  # sınırlı bekleme biter; teslim halen bloklu
        assert worker._handoff_thread.is_alive()
        with pytest.raises(RuntimeError, match="başka bir süreç"):
            AlarmJobStore(path)
        birak.set()

        def acilabildi_mi():
            try:
                reopened = AlarmJobStore(path)
            except RuntimeError:
                return False
            try:
                return reopened.get("a")["state"] == beklenen
            finally:
                reopened.close()

        assert _bekle(acilabildi_mi, 3)
    finally:
        # Başlangıç assertion'ı başarısız olsa bile işçiyi ve depo kilidini
        # sonraki testlere taşımayalım. Üretimde gecikmiş kapatma ayrı daemon'dadır.
        birak.set()
        if bridge._runtime() is not None:
            bridge.durdur()
        original_stop(3)
        _bekle(lambda: store._owner_lock.closed, 3)


# --- Formasyon yolu -----------------------------------------------------------

def test_formasyon_kuyruga_alinir_tarama_beklemez_ve_ai_karti_tek_mesaj_gider(
        kuyruk, telegram, monkeypatch):
    bekle = threading.Event()
    _ai_ayarla(monkeypatch, bekle=bekle)
    notifier = _notifier(monkeypatch)
    assert kuyruk.baslat(notifier)

    alert = _alarm()
    sonuc = _kuyruga_al(notifier, alert, _cerceve())
    # Tarama AI'ı beklemedi: kanca anında döndü, hiçbir mesaj gönderilmedi.
    assert sonuc["kuyrukta"] is True
    assert sonuc["gonderildi"] is False
    assert notifier._son_engel == "ai_kuyruk"
    assert telegram == []
    assert _bekle(lambda: kuyruk.durum()["depo"]["calisan"] == 1)

    bekle.set()
    assert _bekle(lambda: len(telegram) >= 2)
    assert len(telegram) == 2
    assert {c["chat_id"] for c in telegram} == {"1001", "-100999"}
    assert all(c["text"] == _ai_metni("BIMAS") for c in telegram)
    assert _bekle(lambda: kuyruk.durum()["depo"]["tamamlanan"] == 1)
    assert kuyruk.durum()["kopru_sayaclari"]["ai_ile_teslim"] == 1
    assert notifier._delivery.status()["ai_kuyrukta"] == 0
    assert notifier._delivery.already_done(alert)


def test_depo_hatasinda_duz_kart_hemen_gider_ve_ayirma_kalmaz(kuyruk, telegram, monkeypatch):
    _ai_ayarla(monkeypatch)
    notifier = _notifier(monkeypatch)
    assert kuyruk.baslat(notifier)

    def _patla(*args, **kwargs):
        raise OSError("disk dolu")

    monkeypatch.setattr(kuyruk._runtime().store, "submit", _patla)
    sonuc = _kuyruga_al(notifier, _alarm(), _cerceve(), senkron_public=True)
    assert sonuc["kuyrukta"] is False
    assert sonuc["gonderildi"] is True
    assert notifier._son_engel != "ai_kuyruk"
    assert {c["chat_id"] for c in telegram} == {"1001", "-100999"}
    assert all("🧭 KARAR" not in c["text"] and "BIMAS" in c["text"] for c in telegram)
    # Kuyruk ayırması geri bırakıldı: defterde hayalet bekleyen yok.
    assert notifier._delivery.status()["ai_kuyrukta"] == 0
    assert kuyruk.durum()["kopru_sayaclari"]["kuyruga_alinamadi"] == 1
    assert kuyruk.durum()["depo"]["bekleyen"] == 0


def test_serilestirilemeyen_payload_duz_karta_duser(kuyruk, telegram, monkeypatch):
    _ai_ayarla(monkeypatch)
    notifier = _notifier(monkeypatch)
    assert kuyruk.baslat(notifier)
    # Zaman indeksli olmayan çerçeve kuyruğa yazılamaz; alarm yine de gider.
    bozuk = pd.DataFrame({"Close": [1.0, 2.0, 3.0]})
    sonuc = _kuyruga_al(notifier, _alarm(), bozuk, senkron_public=True)
    assert sonuc["kuyrukta"] is False
    assert sonuc["gonderildi"] is True
    assert len(telegram) == 2
    assert notifier._delivery.status()["ai_kuyrukta"] == 0
    assert kuyruk.durum()["depo"]["bekleyen"] == 0


def test_kuyruk_doluysa_yeni_olay_duz_kartla_gider(kuyruk, telegram, monkeypatch):
    monkeypatch.setattr(config, "AI_ALARM_KUYRUK_DERINLIK", 1)
    bekle = threading.Event()
    _ai_ayarla(monkeypatch, bekle=bekle)
    notifier = _notifier(monkeypatch)
    assert kuyruk.baslat(notifier)

    ilk = _kuyruga_al(notifier, _alarm("BIMAS", "F-1"), _cerceve())
    ikinci = _kuyruga_al(notifier, _alarm("THYAO", "F-2"), _cerceve(), senkron_public=True)
    assert ilk["kuyrukta"] is True
    assert ikinci["kuyrukta"] is False
    assert ikinci["gonderildi"] is True
    assert any(c["chat_id"] == "1001" and "THYAO" in c["text"] for c in telegram)
    assert all("🧭 KARAR" not in c["text"] for c in telegram)

    bekle.set()
    assert _bekle(lambda: len(telegram) == 4)
    assert sum(1 for c in telegram if "THYAO" in c["text"]) == 2
    assert sum(1 for c in telegram if "🧭 KARAR" in c["text"]) == 2


def test_ai_hatasinda_duz_kart_tek_mesaj_gider(kuyruk, telegram, monkeypatch):
    _ai_ayarla(monkeypatch, hata=RuntimeError("sağlayıcı yok"))
    notifier = _notifier(monkeypatch)
    assert kuyruk.baslat(notifier)
    assert _kuyruga_al(notifier, _alarm(), _cerceve())["kuyrukta"] is True
    assert _bekle(lambda: len(telegram) >= 2)
    assert len(telegram) == 2
    assert all("🧭 KARAR" not in c["text"] and "BIMAS" in c["text"] for c in telegram)
    assert _bekle(lambda: kuyruk.durum()["depo"]["tamamlanan"] == 1)
    assert kuyruk.durum()["kopru_sayaclari"]["duz_kart_teslim"] == 1


def test_sure_asiminda_duz_kart_gec_ai_yaniti_ikinci_kart_uretmez(kuyruk, telegram, monkeypatch):
    monkeypatch.setattr(config, "ai_alarm_is_butce_sn", lambda: 0.3)
    bekle = threading.Event()
    _ai_ayarla(monkeypatch, bekle=bekle)
    notifier = _notifier(monkeypatch)
    assert kuyruk.baslat(notifier)
    assert _kuyruga_al(notifier, _alarm(), _cerceve())["kuyrukta"] is True

    assert _bekle(lambda: len(telegram) >= 2)
    assert len(telegram) == 2
    assert all("🧭 KARAR" not in c["text"] for c in telegram)
    assert _bekle(lambda: kuyruk.durum()["depo"]["tamamlanan"] == 1)

    bekle.set()  # AI yanıtı bütçeden sonra gelir
    assert _bekle(lambda: kuyruk.durum()["sayaclar"]["gec_sonuc_dustu"] == 1)
    time.sleep(0.3)
    assert len(telegram) == 2  # ikinci kart yok
    assert kuyruk.durum()["sayaclar"]["zaman_asimi"] == 1


def test_yeniden_baslatma_bekleyen_isi_kaybetmez(kuyruk, telegram, monkeypatch):
    bekle = threading.Event()
    _ai_ayarla(monkeypatch, bekle=bekle)
    notifier = _notifier(monkeypatch)
    assert kuyruk.baslat(notifier)
    assert _kuyruga_al(notifier, _alarm(), _cerceve())["kuyrukta"] is True
    assert _bekle(lambda: kuyruk.durum()["depo"]["calisan"] == 1)

    kuyruk.durdur()  # süreç düşer: iş `running` kalır
    assert kuyruk.durum()["aktif"] is False
    bekle.set()      # eski AI iş parçacığı geç sonuçla döner (depo kapalı)
    _ai_ayarla(monkeypatch)

    assert kuyruk.baslat(notifier)
    assert _bekle(lambda: len(telegram) >= 2)
    assert len(telegram) == 2
    assert all(c["text"] == _ai_metni("BIMAS") for c in telegram)
    # Ağ isteğinin kaydedilmesi, işçinin SQLite durumunu tamamlamasından öncedir.
    assert _bekle(lambda: kuyruk.durum()["depo"]["tamamlanan"] == 1)


def test_eszamanli_isler_her_biri_bir_kez_teslim_edilir(kuyruk, telegram, monkeypatch):
    bekle = threading.Event()
    _ai_ayarla(monkeypatch, bekle=bekle)
    notifier = _notifier(monkeypatch)
    assert kuyruk.baslat(notifier)
    for sembol in ("BIMAS", "THYAO", "ASELS"):
        assert _kuyruga_al(notifier, _alarm(sembol, f"F-{sembol}"), _cerceve())["kuyrukta"]
    assert telegram == []
    assert _bekle(lambda: kuyruk.durum()["depo"]["calisan"] == 3)  # üçü paralel

    bekle.set()
    assert _bekle(lambda: len(telegram) >= 6)
    assert len(telegram) == 6
    for sembol in ("BIMAS", "THYAO", "ASELS"):
        assert sum(1 for c in telegram if c["chat_id"] == "1001" and sembol in c["text"]) == 1
        assert sum(1 for c in telegram if c["chat_id"] == "-100999" and sembol in c["text"]) == 1


def test_ayni_olay_iki_kez_kuyruga_alinmaz_ve_tek_kart_gider(kuyruk, telegram, monkeypatch):
    bekle = threading.Event()
    _ai_ayarla(monkeypatch, bekle=bekle)
    notifier = _notifier(monkeypatch)
    assert kuyruk.baslat(notifier)
    ilk = _kuyruga_al(notifier, _alarm(), _cerceve())
    ikinci = _kuyruga_al(notifier, _alarm(), _cerceve())  # aynı olay yeniden tespit
    assert ilk["kuyrukta"] is True and ikinci["kuyrukta"] is True
    assert ilk["gonderildi"] is False and ikinci["gonderildi"] is False
    depo = kuyruk.durum()["depo"]
    assert depo["bekleyen"] + depo["calisan"] == 1

    bekle.set()
    assert _bekle(lambda: len(telegram) >= 2)
    assert len(telegram) == 2

    # Teslimden sonra yeniden tespit: ne kuyruğa girer ne kart basar.
    ucuncu = _kuyruga_al(notifier, _alarm(), _cerceve())
    assert ucuncu["gonderildi"] is False
    assert ucuncu.get("kuyrukta") is None
    time.sleep(0.3)
    assert len(telegram) == 2


def test_hedef_degisirse_gonderim_yapilmaz_ve_incelemede_kalir(kuyruk, telegram, monkeypatch):
    bekle = threading.Event()
    _ai_ayarla(monkeypatch, bekle=bekle)
    notifier = _notifier(monkeypatch)
    assert kuyruk.baslat(notifier)
    assert _kuyruga_al(notifier, _alarm(), _cerceve())["kuyrukta"] is True
    assert _bekle(lambda: kuyruk.durum()["depo"]["calisan"] == 1)

    notifier.chat_id = "2002"
    notifier.public_chat_id = "-100888"
    bekle.set()

    assert _bekle(lambda: kuyruk.durum()["depo"]["inceleme"] == 1)
    assert telegram == []
    assert notifier._delivery.status()["ai_kuyrukta"] == 0  # ayırma geri bırakıldı
    assert kuyruk.durum()["kopru_sayaclari"]["teslim_inceleme"] == 1
    time.sleep(0.3)
    assert telegram == []

    # Görünürlük: /health özeti incelemeyi neden olarak yazar.
    monkeypatch.setattr(main_mod, "_notifier_ref", notifier, raising=False)
    from bot.commands import _bildirim_sagligi

    saglik = _bildirim_sagligi()
    assert saglik["ai_alarm_kuyrugu"]["aktif"] is True
    assert any("AI alarm kuyruğu inceleme: 1" in n for n in saglik["nedenler"])
    assert saglik["durum"] == "inceleme"


@pytest.mark.parametrize("queue,reason", [
    ({"aktif": True, "hata": "OperationalError"}, "AI alarm kuyruğu durumu okunamadı"),
    ({"aktif": True, "calisiyor": True, "teslim_calisiyor": False}, "AI alarm teslim işçisi durdu"),
])
def test_ai_kuyruk_durum_hatasi_saglikta_inceleme_olur(monkeypatch, queue, reason):
    """Kayıp durum veya ölü teslim işçisi /health'te sessizce yeşil görünmez."""
    from bot.commands import _bildirim_sagligi

    notifier = SimpleNamespace(enabled=True, public_enabled=False,
                               gonderim_durumu=lambda: {"ai_alarm_kuyrugu": queue})
    monkeypatch.setattr(main_mod, "_notifier_ref", notifier)
    saglik = _bildirim_sagligi()
    assert saglik["durum"] == "inceleme"
    assert reason in saglik["nedenler"]
    mesaj = main_mod._komut_durum("")
    assert reason in mesaj
    if "hata" in queue:
        assert "0 bekliyor" not in mesaj


def test_kuyruk_bekleme_siniri_ai_calismadan_duz_kart(kuyruk, telegram, monkeypatch):
    monkeypatch.setattr(config, "AI_ALARM_ESZAMANLI", 1)
    monkeypatch.setattr(config, "AI_ALARM_KUYRUK_BEKLEME_SN", 0.3)
    bekle = threading.Event()
    sayac: list = []
    _ai_ayarla(monkeypatch, bekle=bekle, sayac=sayac)
    notifier = _notifier(monkeypatch)
    assert kuyruk.baslat(notifier)
    assert _kuyruga_al(notifier, _alarm("BIMAS", "F-1"), _cerceve())["kuyrukta"]
    assert _kuyruga_al(notifier, _alarm("THYAO", "F-2"), _cerceve())["kuyrukta"]

    assert _bekle(lambda: len(telegram) >= 2)
    assert all("THYAO" in c["text"] and "🧭 KARAR" not in c["text"] for c in telegram)
    assert sayac == ["BIMAS"]  # sıradaki iş için AI hiç çağrılmadı
    assert kuyruk.durum()["sayaclar"]["kuyruk_bekleme_asimi"] == 1

    bekle.set()
    assert _bekle(lambda: len(telegram) == 4)
    assert sum(1 for c in telegram if "🧭 KARAR" in c["text"]) == 2


def test_teslim_aktarimi_basarisizsa_is_hazir_kalir_sonra_teslim_edilir(
        kuyruk, telegram, monkeypatch):
    _ai_ayarla(monkeypatch)
    notifier = _notifier(monkeypatch)
    assert kuyruk.baslat(notifier)
    gercek = notifier._delivery.submit
    deneme = {"n": 0}

    def _submit(data):
        deneme["n"] += 1
        if deneme["n"] == 1:
            raise OSError("disk dolu")
        return gercek(data)

    monkeypatch.setattr(notifier._delivery, "submit", _submit)
    assert _kuyruga_al(notifier, _alarm(), _cerceve())["kuyrukta"]
    assert _bekle(lambda: kuyruk.durum()["depo"]["teslim_bekleyen"] == 1)
    assert _bekle(lambda: kuyruk.durum()["depo"]["tamamlanan"] == 1)
    assert deneme["n"] == 2
    # İlk denemede public gitti; yeniden deneme yalnız DM'i tamamladı.
    assert len(telegram) == 2
    assert all(row["text"] == _ai_metni("BIMAS") for row in telegram)
    assert {c["chat_id"] for c in telegram} == {"1001", "-100999"}


def test_belirsiz_dm_ai_isinde_tekrarlanmaz_ama_teslim_kuyrugu_yeniden_deneyebilir(kuyruk, monkeypatch):
    cagrilar: list[dict] = []

    class _Yanit:
        status_code = 200
        text = '{"ok":true}'

        def json(self):
            return {"ok": True}

    def _post(url, json=None, timeout=None, **kwargs):
        govde = json or {}
        cagrilar.append({"chat_id": str(govde.get("chat_id"))})
        if str(govde.get("chat_id")) == "1001":
            raise requests.exceptions.Timeout("yanıt alınamadı")
        return _Yanit()

    monkeypatch.setattr(requests, "post", _post)
    _ai_ayarla(monkeypatch)
    notifier = _notifier(monkeypatch)
    assert kuyruk.baslat(notifier)
    assert _kuyruga_al(notifier, _alarm(), _cerceve())["kuyrukta"]

    # DM denemesi belirsiz: defter satırı bekler, işçi işi yeniden denemez.
    assert _bekle(lambda: kuyruk.durum()["depo"]["tamamlanan"] == 1)
    time.sleep(1.5)
    assert sum(1 for c in cagrilar if c["chat_id"] == "1001") == 1
    assert notifier._delivery.status()["pending"] == 1
    assert kuyruk.durum()["depo"]["teslim_bekleyen"] == 0
    # Ayrı normal DM FIFO'su hata belirsiz olsa da ileride yeniden dener.
    # force yalnız 30 sn backoff'u atlar; gerçek ağ isteği yapılmaz. İlk
    # isteği Telegram işlemişse bu politika çift mesaj üretebilir.
    notifier._delivery.flush(force=True)
    assert sum(1 for c in cagrilar if c["chat_id"] == "1001") == 2
    assert notifier._delivery.status()["pending"] == 1


def test_kuyruk_kapali_iken_alarmlar_duz_kartla_gider(telegram, monkeypatch):
    monkeypatch.setattr(config, "AI_ALARM_KUYRUK_AKTIF", False)
    bridge.durdur()
    notifier = _notifier(monkeypatch)
    assert bridge.baslat(notifier) is False
    assert bridge.kuyruk_aktif() is False
    assert bridge.durum()["neden"] == "kapali"
    sonuc = _kuyruga_al(notifier, _alarm(), _cerceve(), senkron_public=True)
    assert sonuc["kuyrukta"] is False
    assert sonuc["gonderildi"] is True
    assert len(telegram) == 2
    assert notifier.gonderim_durumu()["ai_alarm_kuyrugu"]["aktif"] is False


def test_karsiligi_olmayan_ayirma_acilista_temizlenir(kuyruk, telegram, monkeypatch):
    notifier = _notifier(monkeypatch)
    # Süreç, ayırma yapıp işi kuyruğa yazamadan düşmüş gibi: defterde hayalet var.
    assert notifier._delivery.reserve(_alarm())
    assert notifier._delivery.status()["ai_kuyrukta"] == 1
    assert kuyruk.baslat(notifier)
    assert notifier._delivery.status()["ai_kuyrukta"] == 0
    # Aynı olay artık yeniden kuyruğa alınabilir (tekrar sayılmaz).
    assert _kuyruga_al(notifier, _alarm(), _cerceve())["kuyrukta"] is True


def test_acilista_kuyruktaki_ayirmalar_korunur(kuyruk, telegram, monkeypatch):
    bekle = threading.Event()
    _ai_ayarla(monkeypatch, bekle=bekle)
    notifier = _notifier(monkeypatch)
    assert kuyruk.baslat(notifier)
    assert _kuyruga_al(notifier, _alarm(), _cerceve())["kuyrukta"]
    assert notifier._delivery.status()["ai_kuyrukta"] == 1

    # Süreç yeniden başlıyor: bekleyen iş depoda, ayırması defterde kalmalı.
    kuyruk.durdur()
    assert kuyruk.baslat(notifier)
    assert notifier._delivery.status()["ai_kuyrukta"] == 1
    assert _bekle(lambda: kuyruk.durum()["depo"]["calisan"] == 1)

    bekle.set()
    assert _bekle(lambda: len(telegram) == 2)
    assert _bekle(lambda: notifier._delivery.status()["ai_kuyrukta"] == 0)


def test_teslim_durumlari_gonderim_durumunda_gorunur(kuyruk, telegram, monkeypatch):
    bekle = threading.Event()
    _ai_ayarla(monkeypatch, bekle=bekle)
    notifier = _notifier(monkeypatch)
    assert kuyruk.baslat(notifier)
    assert _kuyruga_al(notifier, _alarm(), _cerceve())["kuyrukta"]
    assert _bekle(lambda: kuyruk.durum()["depo"]["calisan"] == 1)

    gd = notifier.gonderim_durumu()["ai_alarm_kuyrugu"]
    assert gd["aktif"] is True and gd["calisiyor"] is True
    assert gd["teslim_calisiyor"] is True
    assert gd["depo"]["calisan"] == 1
    assert gd["depo"]["yol"].endswith("ai_alarm_kuyrugu.sqlite")
    # Dizin verilmesi (burada geçici tmp_path) kalıcı disk kanıtı değildir.
    assert gd["gecici_disk"] is None
    assert gd["disk_kaliciligi"] == "dogrulanmadi"
    assert gd["eszamanli"] == 3 and gd["is_butcesi_sn"] == 30

    monkeypatch.setattr(main_mod, "_notifier_ref", notifier, raising=False)
    mesaj = main_mod._komut_durum("")
    assert "kuyruk diski kalıcılığı doğrulanmadı" in mesaj
    assert "bekleyen işler" in mesaj

    bekle.set()
    assert _bekle(lambda: notifier.gonderim_durumu()["ai_alarm_kuyrugu"]["depo"]["tamamlanan"] == 1)


@pytest.mark.parametrize("ozel_kuyruk_dizini", [False, True])
def test_kuyruk_yolundan_disk_kaliciligi_cikarilmaz(kuyruk, tmp_path, monkeypatch, ozel_kuyruk_dizini):
    """Gerek açık kuyruk yolu gerek DATA_DIR devri için mount kontrolü şarttır."""
    override = tmp_path / "explicit" if ozel_kuyruk_dizini else ""
    monkeypatch.setattr(config, "AI_ALARM_KUYRUK_DIZINI", str(override))
    notifier = _DummyNotifier()
    assert kuyruk.baslat(notifier, data_dir=str(tmp_path / "data"))
    durum = kuyruk.durum()
    expected_dir = override if ozel_kuyruk_dizini else tmp_path / "data"
    assert durum["depo"]["yol"] == str(expected_dir / "ai_alarm_kuyrugu.sqlite")
    assert durum["gecici_disk"] is None
    assert durum["disk_kaliciligi"] == "dogrulanmadi"


# --- Stabil 4s yolu -----------------------------------------------------------

def test_stabil_kuyruga_alinir_state_isaretlenir_ve_tek_kart_gider(kuyruk, monkeypatch, tmp_path):
    bekle = threading.Event()
    _ai_ayarla(monkeypatch, bekle=bekle)
    notifier = _DummyNotifier()
    assert kuyruk.baslat(notifier)
    durum_yolu = str(tmp_path / "stabil_state.json")
    cerceveler = {"BIMAS": (_cerceve(), None, pd.Timestamp.now(tz="Europe/Istanbul"))}
    cand = _stabil_candi()

    ozet = dispatch_stabil_scan_candidates([cand], notifier, state_path=durum_yolu,
                                           frames_by_symbol=cerceveler)
    assert ozet["kuyruga_alinan"] == 1
    assert ozet["tekil_gonderilen"] == 0
    assert notifier.dm == [] and notifier.pub == []  # tarama beklemedi
    assert not (tmp_path / "stabil_state.json").exists()

    bekle.set()
    assert _bekle(lambda: len(notifier.dm) == 1 and len(notifier.pub) == 1)
    assert notifier.dm[0] == notifier.pub[0] == _ai_metni("BIMAS")
    assert _bekle(lambda: (tmp_path / "stabil_state.json").exists())
    durum = json.loads((tmp_path / "stabil_state.json").read_text(encoding="utf-8"))
    assert durum["symbols"]["BIMAS"]["last_bar_open"] == cand.bar_open_ts
    assert kuyruk.durum()["kopru_sayaclari"]["ai_ile_teslim"] == 1

    # Aynı aday yeniden gelse ikinci kart basılmaz.
    ozet2 = dispatch_stabil_scan_candidates([cand], notifier, state_path=durum_yolu,
                                            frames_by_symbol=cerceveler)
    assert ozet2["tekil_gonderilen"] == 0
    time.sleep(0.3)
    assert len(notifier.dm) == 1 and len(notifier.pub) == 1


def test_stabil_ai_hatasinda_duz_kart_ve_state_isareti(kuyruk, monkeypatch, tmp_path):
    _ai_ayarla(monkeypatch, hata=RuntimeError("sağlayıcı yok"))
    notifier = _DummyNotifier()
    assert kuyruk.baslat(notifier)
    durum_yolu = str(tmp_path / "stabil_state.json")
    cerceveler = {"BIMAS": (_cerceve(), None, pd.Timestamp.now(tz="Europe/Istanbul"))}
    assert dispatch_stabil_scan_candidates([_stabil_candi()], notifier, state_path=durum_yolu,
                                           frames_by_symbol=cerceveler)["kuyruga_alinan"] == 1
    assert _bekle(lambda: len(notifier.dm) == 1 and len(notifier.pub) == 1)
    assert "🧭 KARAR" not in notifier.dm[0]
    assert "BIMAS" in notifier.dm[0]
    assert _bekle(lambda: (tmp_path / "stabil_state.json").exists())
    assert kuyruk.durum()["kopru_sayaclari"]["duz_kart_teslim"] == 1


# --- Teknik tetikleme (yeni domain) yolu --------------------------------------

def test_domain_kuyruga_alinir_state_isaretlenir_ve_tek_kart_gider(kuyruk, monkeypatch, tmp_path):
    monkeypatch.setattr(config, "YENI_DOMAIN_ALARM", True)
    bekle = threading.Event()
    _ai_ayarla(monkeypatch, bekle=bekle)
    notifier = _DummyNotifier()
    assert kuyruk.baslat(notifier)
    durum_yolu = str(tmp_path / "domain_state.json")
    cerceveler = {"BIMAS": (_cerceve(), None, pd.Timestamp.now(tz="Europe/Istanbul"))}
    cand = _domain_candi()

    ozet = dispatch_domain_alarm_candidates([cand], notifier, state_path=durum_yolu,
                                            frames_by_symbol=cerceveler)
    assert ozet["kuyruga_alinan"] == 1
    assert ozet["tekil_gonderilen"] == 0
    assert notifier.dm == [] and notifier.pub == []

    # Önceki barın kartı kuyruktayken aynı sembol/TF için yeni aday bastırılır.
    yeni_bar = _domain_candi("2026-09-26T14:00:00+03:00", "2026-09-26T18:00:00+03:00", 106)
    ozet2 = dispatch_domain_alarm_candidates([yeni_bar], notifier, state_path=durum_yolu,
                                             frames_by_symbol=cerceveler)
    assert ozet2["filtrelendi"] == 1
    assert ozet2["kuyruga_alinan"] == 0

    bekle.set()
    assert _bekle(lambda: len(notifier.dm) == 1 and len(notifier.pub) == 1)
    assert notifier.dm[0] == notifier.pub[0] == _ai_metni("BIMAS")
    assert _bekle(lambda: (tmp_path / "domain_state.json").exists())
    durum = json.loads((tmp_path / "domain_state.json").read_text(encoding="utf-8"))
    assert durum["slots"]["BIMAS|4h"]["last_bar_open"] == cand.bar_open


def test_domain_ai_hatasinda_duz_kart_ve_state_isareti(kuyruk, monkeypatch, tmp_path):
    monkeypatch.setattr(config, "YENI_DOMAIN_ALARM", True)
    _ai_ayarla(monkeypatch, hata=RuntimeError("sağlayıcı yok"))
    notifier = _DummyNotifier()
    assert kuyruk.baslat(notifier)
    durum_yolu = str(tmp_path / "domain_state.json")
    cerceveler = {"BIMAS": (_cerceve(), None, pd.Timestamp.now(tz="Europe/Istanbul"))}
    assert dispatch_domain_alarm_candidates([_domain_candi()], notifier, state_path=durum_yolu,
                                            frames_by_symbol=cerceveler)["kuyruga_alinan"] == 1
    assert _bekle(lambda: len(notifier.dm) == 1 and len(notifier.pub) == 1)
    assert "🧭 KARAR" not in notifier.dm[0]
    assert _bekle(lambda: (tmp_path / "domain_state.json").exists())
    assert kuyruk.durum()["kopru_sayaclari"]["duz_kart_teslim"] == 1


def test_kuyruk_kapali_iken_senkron_yollar_kisa_butce_ister(monkeypatch, tmp_path):
    """Kuyruk dışı senkron yollar AI'ı kısa bütçeyle çağırır (tarama bloklanmasın)."""
    monkeypatch.setattr(config, "AI_ALARM_KUYRUK_AKTIF", False)
    monkeypatch.setattr(config, "YENI_DOMAIN_ALARM", True)
    bridge.durdur()
    cagrilar: list[dict] = []

    def _replacement(**kwargs):
        cagrilar.append(kwargs)
        return _ai_metni(str(kwargs.get("symbol")))

    monkeypatch.setattr(ai_service, "build_ai_replacement_text_for_signal", _replacement)
    notifier = _DummyNotifier()
    cerceveler = {"BIMAS": (_cerceve(), None, pd.Timestamp.now(tz="Europe/Istanbul"))}
    assert dispatch_stabil_scan_candidates(
        [_stabil_candi()], notifier, state_path=str(tmp_path / "s.json"),
        frames_by_symbol=cerceveler)["tekil_gonderilen"] == 1
    assert dispatch_domain_alarm_candidates(
        [_domain_candi()], notifier, state_path=str(tmp_path / "d.json"),
        frames_by_symbol=cerceveler)["tekil_gonderilen"] == 1
    assert [c["senkron_yedek"] for c in cagrilar] == [True, True]
    assert len(notifier.dm) == 2 and len(notifier.pub) == 2


def test_formasyon_senkron_cagrisi_kisa_butce_ister():
    """`bot/scan.py` senkron AI çağrısı da kısa bütçeyi istemeli (kaynak denetimi)."""
    import ast
    from pathlib import Path

    agac = ast.parse((Path(__file__).resolve().parent.parent / "bot" / "scan.py").read_text(encoding="utf-8"))
    bayraklar = [
        kw.value
        for dugum in ast.walk(agac)
        if isinstance(dugum, ast.Call) and isinstance(dugum.func, ast.Name)
        and dugum.func.id == "enrich_alarm_with_ai"
        for kw in dugum.keywords
        if kw.arg == "senkron_yedek"
    ]
    assert bayraklar
    assert all(isinstance(b, ast.Constant) and b.value is True for b in bayraklar)


@pytest.mark.parametrize("route, missing, provider_fails, warning", [
    ("formation", True, False, "1 saatlik 2, 2 saatlik 1 kapanmış mum"),
    ("formation", False, False, None),
    ("formation", True, True, "1 saatlik 2, 2 saatlik 1 kapanmış mum"),
    ("stabil", True, False, "1 saatlik 2, 2 saatlik 1 kapanmış mum"),
    ("domain", True, False, "1 saatlik 2, 2 saatlik 1 kapanmış mum"),
    ("timeout", True, False, "1 saatlik 2, 2 saatlik 1 kapanmış mum"),
])
def test_real_alarm_pipeline_provider_to_both_targets_with_automatic_coverage(
        kuyruk, telegram, monkeypatch, tmp_path, route, missing, provider_fails, warning):
    """Real packet, prompt, validation, SQLite worker and delivery; mock only HTTP."""
    import httpx
    from ai_prompt.client import AIClientRouter, ApiWrapperClient, GeminiFreeClient
    from test_ai_live_integration import _load_bimas_1h_frame

    cutoff = pd.Timestamp("2026-09-25 15:35", tz="Europe/Istanbul")
    frame = _load_bimas_1h_frame()
    day = cutoff.normalize()
    expected = pd.date_range(day + pd.Timedelta(hours=9, minutes=30), periods=6, freq="h")
    # The fixture's historical rows aren't guaranteed to cover this session completely.
    # Assemble its complete session from real OHLCV rows with fixed timestamps.
    today = frame.iloc[-6:].set_axis(expected)
    frame = pd.concat([frame.loc[frame.index < day], today.iloc[:4] if missing else today])
    requests_seen = []
    reply = ("🧠 BAĞLAM\nAna zaman dilimindeki tetik, mevcut kısa yapıdan destek alıyor; "
             "geniş zaman diliminde aynı yön henüz doğrulanmadı.\n\n"
             "⚠️ İZLENECEK\nSeans kapsamı eksik ve ana TF güncelliği gecikmiş; eldeki veriyle yeni teyit çıkarılamaz.")

    elapsed = [0.0]
    budgets = []

    def provider(req):
        requests_seen.append(json.loads(req.content))
        if route == "timeout":
            budget = req.extensions["timeout"]["read"]
            budgets.append(budget)
            elapsed[0] += budget
            raise httpx.ReadTimeout("provider did not send data", request=req)
        if provider_fails:
            return httpx.Response(503, text="test provider unavailable")
        return httpx.Response(200, text="data: " + json.dumps({"status": "done", "text": reply}) + "\n\n")

    providers = [ApiWrapperClient("https://wrap.example.test", "test-key",
                                  transport=httpx.MockTransport(provider))]
    if route == "timeout":
        monkeypatch.setattr(config, "AI_ALARM_TOPLAM_BUTCE_SN", 420)
        monkeypatch.setattr(config, "AI_ALARM_SAGLAYICI_BUTCE_SN", 420)
        monkeypatch.setattr(config, "AI_ALARM_OKUMA_SN", 0)
        def gemini(req):
            budgets.append(req.extensions["timeout"]["read"])
            return httpx.Response(200, json={"candidates": [{"content": {"parts": [{"text": reply}]}}]})
        providers.append(GeminiFreeClient("test-key", name="gemini_free_1",
                                          transport=httpx.MockTransport(gemini)))
    router = AIClientRouter(providers, clock=lambda: elapsed[0])
    monkeypatch.setattr(ai_service, "get_shared_live_router", lambda: router)
    if route in {"formation", "timeout"}:
        notifier = _notifier(monkeypatch)
        assert kuyruk.baslat(notifier)
        alert = _alarm()
        alert["timeframe"] = "2h"
        assert _kuyruga_al(notifier, alert, frame, as_of=cutoff)["kuyrukta"]
        assert _bekle(lambda: len(telegram) == 2)
        assert {row["chat_id"] for row in telegram} == {"1001", "-100999"}
        public, dm = [next(row["text"] for row in telegram if row["chat_id"] == target)
                      for target in ("-100999", "1001")]
    else:
        notifier = _DummyNotifier()
        assert kuyruk.baslat(notifier)
        monkeypatch.setattr(config, "YENI_DOMAIN_ALARM", True)
        frames = {"BIMAS": (frame, None, cutoff)}
        dispatch, candidate = ((dispatch_stabil_scan_candidates, _stabil_candi()) if route == "stabil"
                               else (dispatch_domain_alarm_candidates, _domain_candi()))
        assert dispatch([candidate], notifier, frames_by_symbol=frames,
                        state_path=str(tmp_path / "state.json"))["kuyruga_alinan"] == 1
        assert _bekle(lambda: len(notifier.dm) == len(notifier.pub) == 1)
        dm, public = notifier.dm[0], notifier.pub[0]
    assert len(requests_seen) == (2 if provider_fails else 1)
    if route == "timeout":
        assert budgets == [45.0, 375.0]
    if provider_fails:
        assert all("BIMAS grafiğinde eldeki kapanışlar" not in row["text"] for row in telegram)
        # Public may wrap a plain card for phone width; verify the footer content.
        assert all(warning in " ".join(row["text"].split()).split("Veri durumu (otomatik):")[-1]
                   for row in telegram)
    else:
        # DM ve public aynı AI bölümlerini taşır; public biçimleyici uzun başlığı sarabilir.
        for text in (dm, public):
            assert "🧠 BAĞLAM" in text and "⚠️ İZLENECEK" in text
    if warning:
        assert warning in requests_seen[0]["prompt"] and "yeni teyit çıkarma" in requests_seen[0]["prompt"]
        assert dm.count("Veri durumu (otomatik)") == 1 and warning in dm.splitlines()[-1]
        if route in {"formation", "timeout"}:
            assert "120 dk gerisinde" in dm.splitlines()[-1]
    else:
        assert "Veri durumu (otomatik)" not in dm


def test_public_handoff_failure_does_not_complete_or_rebuild_ai_alarm(kuyruk, telegram, monkeypatch):
    ai_calls = []
    _ai_ayarla(monkeypatch, sayac=ai_calls)
    notifier = _notifier(monkeypatch)
    original = notifier.public_kuyruk
    attempted = []

    def temporary_full(alert):
        attempted.append(alert.get("ai_yorum_mesaji"))
        return original(alert) if len(attempted) > 1 else False

    monkeypatch.setattr(notifier, "public_kuyruk", temporary_full)
    assert kuyruk.baslat(notifier)
    assert _kuyruga_al(notifier, _alarm(), _cerceve())["kuyrukta"]
    assert _bekle(lambda: kuyruk.durum()["depo"]["tamamlanan"] == 1)
    assert ai_calls == ["BIMAS"]
    assert attempted == [_ai_metni("BIMAS")] * 2
    assert len(telegram) == 2
    assert {row["chat_id"] for row in telegram} == {"1001", "-100999"}
    assert all(row["text"] == _ai_metni("BIMAS") for row in telegram)
