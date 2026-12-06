"""Bildirim kuyruğu zehirli-satır düzeltmeleri (2026-11-15 incelemesi).

Sorun: DeliveryOutbox FIFO'sunda tek bir kalıcı bozuk satır (tekrar kapısına
takılan, karesi hiç üretilemeyen ya da metni hiç gidemeyen) arkadaki bütün
bildirimleri sonsuza kadar kilitleyebiliyordu; süreç uyanık, /health 200
iken Telegram'a hiçbir şey gitmiyordu.
"""
from datetime import timedelta
from types import SimpleNamespace

from notification_delivery import DeliveryOutbox


def _alert(stock="TCELL", identity="formation-1"):
    return dict(stock_name=stock, timeframe="1h", formation_id=identity,
                state="KIRILIM_TEYITLI", pattern_name="Alçalan Kama",
                break_dir=-1,
                grafik_verisi={"goruntular": [{"tf": "1h", "goruntu": {"tf_kisa": "1h"}}]})


def _owner(events, **kw):
    base = dict(initial_store_data={}, persistent_store=None,
                can_send=lambda *a, **k: True,
                format_message=lambda d: "metin:" + d["stock_name"],
                _gonder_metin=lambda d: events.append("text:" + d["stock_name"]) or True,
                chat_id="42", public_chat_id="", _grafik_pace=lambda: None,
                grafik_gonderilen=0, _son_engel=None)
    base.update(kw)
    return SimpleNamespace(**base)


def test_tekrar_kapisindaki_satir_kuyrugu_kilitlemez(tmp_path, monkeypatch):
    monkeypatch.setenv("TELEGRAM_GRAFIK", "yok")
    events = []
    own = _owner(events)

    def can_send(stock, *a, **k):
        if stock == "TCELL":
            own._son_engel = "tekrar"
            return False
        own._son_engel = None
        return True

    own.can_send = can_send
    box = DeliveryOutbox(own, tmp_path)
    assert box.submit(_alert("TCELL")) is False  # tekrar: kapatıldı
    assert box.submit(_alert("SISE", "formation-2")) is True  # arkadaki gitti
    assert events == ["text:SISE"]
    assert box.status()["pending"] == 0


def test_kalici_kare_hatasi_uc_denemeden_sonra_metni_serbest_birakir(tmp_path, monkeypatch):
    monkeypatch.setenv("TELEGRAM_GRAFIK", "alarm")
    import grafik
    monkeypatch.setattr(grafik, "kareyi_yaz", lambda *a: (None, {}))
    events = []
    box = DeliveryOutbox(_owner(events), tmp_path)
    assert box.submit(_alert()) is False
    assert events == []
    # 30 sn backoff'u aşıp denemeleri sürdür; 4. denemede metin karesiz gider.
    for _ in range(4):
        clock = box.now()
        monkeypatch.setattr(box, "now", lambda c=clock: c + timedelta(seconds=31))
        box.flush(force=True)
        monkeypatch.setattr(box, "now", DeliveryOutbox.now.__get__(box, DeliveryOutbox))
    assert events == ["text:TCELL"]
    assert box.status()["pending"] == 0


def test_metin_hatasi_backoff_basar_ve_sonsuz_tekrar_olmaz(tmp_path, monkeypatch):
    monkeypatch.setenv("TELEGRAM_GRAFIK", "yok")
    events = []
    own = _owner(events, _gonder_metin=lambda d: False)
    box = DeliveryOutbox(own, tmp_path)
    assert box.submit(_alert()) is False
    row = box.state["rows"][0]
    assert row.get("retry_at")  # backoff basıldı
    assert row.get("attempts") == 1
    assert box.flush() == 0  # backoff dolmadan yeniden denenmez
    assert row.get("attempts") == 1


# --- T5: zehirli satır diğer hisseleri kilitlemez (2026-12-03 incelemesi) ----
def _ilerlet(box, monkeypatch, sn):
    """Kuyruğun saatini `sn` saniye ileri al (backoff süresini aşmak için)."""
    clock = box.now()
    monkeypatch.setattr(box, "now", lambda c=clock: c + timedelta(seconds=sn))


def _saati_geri_al(box, monkeypatch):
    monkeypatch.setattr(box, "now", DeliveryOutbox.now.__get__(box, DeliveryOutbox))


def test_zehirli_satir_arkadaki_bildirimi_kilitlemez(tmp_path, monkeypatch):
    """Metni hiç gidemeyen satır 3 denemeden sonra diğer hisseyi bekletmez."""
    monkeypatch.setenv("TELEGRAM_GRAFIK", "yok")
    events = []
    own = _owner(events, _gonder_metin=lambda d: events.append("text:" + d["stock_name"])
                 or d["stock_name"] != "TCELL")
    box = DeliveryOutbox(own, tmp_path)
    assert box.submit(_alert("TCELL")) is False
    assert box.submit(_alert("SISE", "formation-2")) is False
    assert events == ["text:TCELL"]            # SISE henüz kilitli
    _ilerlet(box, monkeypatch, 31)
    assert box.flush() == 0                     # 2. deneme: hâlâ FIFO kilitli
    _ilerlet(box, monkeypatch, 31)
    assert box.flush() == 1                     # 3. deneme: zehirli → SISE gitti
    assert events == ["text:TCELL"] * 3 + ["text:SISE"]
    assert box.state["rows"][0]["zehirli"] is True
    # Zehirli satır silinmez; sıradaki hisse aynı turda teslim edilmiştir.
    durum = box.status()
    assert durum["pending"] == 1 and durum["zehirli"] == 1
    _saati_geri_al(box, monkeypatch)


def test_zehirli_satir_ayni_hissenin_sirasini_korumaz(tmp_path, monkeypatch):
    """Zehirli satır yüzünden aynı hissenin sonraki olayı öne geçmez."""
    monkeypatch.setenv("TELEGRAM_GRAFIK", "yok")
    events = []
    own = _owner(events, _gonder_metin=lambda d: events.append("text:" + d["stock_name"])
                 or d["stock_name"] != "TCELL")
    box = DeliveryOutbox(own, tmp_path)
    assert box.submit(_alert("TCELL", "formation-1")) is False
    assert box.submit(_alert("TCELL", "formation-2")) is False
    for _ in range(3):
        _ilerlet(box, monkeypatch, 31)
        box.flush()
    assert box.state["rows"][0]["zehirli"] is True
    assert all(e == "text:TCELL" for e in events)
    assert len(events) == 3                      # ikinci olay hiç denenmedi
    _ilerlet(box, monkeypatch, 301)
    box.flush()
    assert len(events) == 4                      # yalnız zehirli satır yeniden denendi
    _saati_geri_al(box, monkeypatch)


def test_zehirli_satir_sil_inmez_yavas_tempoyla_teslim_edilir(tmp_path, monkeypatch):
    """Zehirli satır 5 dk'da bir denenir; hata düzelince teslim kaldığı yerden sürer."""
    monkeypatch.setenv("TELEGRAM_GRAFIK", "yok")
    events = []
    durum = {"bozuk": True}

    def gonder(d):
        events.append("text:" + d["stock_name"])
        return not durum["bozuk"]

    box = DeliveryOutbox(_owner(events, _gonder_metin=gonder), tmp_path)
    assert box.submit(_alert()) is False
    for _ in range(2):
        _ilerlet(box, monkeypatch, 31)
        box.flush()
    row = box.state["rows"][0]
    assert row["zehirli"] is True and row["attempts"] == 3
    _ilerlet(box, monkeypatch, 31)
    assert box.flush() == 0 and row["attempts"] == 3      # 30 sn'de bir denenmez
    _ilerlet(box, monkeypatch, 301)
    durum["bozuk"] = False
    assert box.flush() == 1
    assert events[-1] == "text:TCELL" and box.status()["pending"] == 0
    _saati_geri_al(box, monkeypatch)


def test_metin_hatasi_kareyi_haksiz_yere_dusurmez(tmp_path, monkeypatch):
    """Üç metin hatası kareyi düşürmez (eskiden ortak `attempts` sayacıydı)."""
    monkeypatch.setenv("TELEGRAM_GRAFIK", "alarm")
    import grafik

    def ciz(snapshot, tf):
        yol = tmp_path / "kare.png"
        yol.write_bytes(b"\x89PNG fake")
        return str(yol), {"mum_sayisi": 30}

    monkeypatch.setattr(grafik, "kareyi_yaz", ciz)
    events = []
    durum = {"bozuk": True}

    def gonder(d):
        events.append("text:" + d["stock_name"])
        return not durum["bozuk"]

    box = DeliveryOutbox(_owner(events, _gonder_metin=gonder), tmp_path)
    assert box.submit(_alert()) is False
    for _ in range(2):
        _ilerlet(box, monkeypatch, 31)
        box.flush()
    row = box.state["rows"][0]
    assert row["attempts"] == 3 and row.get("hazirlik_hatalari") is None
    assert not row.get("grafik_atlandi")
    monkeypatch.setattr(box, "send_images", lambda r: events.append("album:" + r["data"]["stock_name"]))
    durum["bozuk"] = False
    _ilerlet(box, monkeypatch, 301)
    assert box.flush() == 1
    assert events[-2:] == ["text:TCELL", "album:TCELL"]
    _saati_geri_al(box, monkeypatch)
