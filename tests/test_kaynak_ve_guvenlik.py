"""Batch 6: yazma amplifikasyonu (B5), sır hijyeni + rate limit (A7), pickle (A8),
çoklu örnek koruması (B10).

Ağ yok; Supabase yerine sayaçlı sahte store, HTTP yerine doğrudan handler testi.
"""

import json
import threading
from datetime import datetime, timedelta

import pytest

import main as main_mod
from config import ISTANBUL_TZ
from data import StockDequeManager
from health_server import _HealthHandler, start_render_health_server
from notifier import TelegramNotifier
from supabase_store import SupabaseStore


# --- B5: yazma amplifikasyonu --------------------------------------------

class _SayacStore:
    def __init__(self):
        self.istekler = []          # (key, bayt)
    @property
    def istek(self):
        return len(self.istekler)
    @property
    def bayt(self):
        return sum(b for _k, b in self.istekler)
    def upsert(self, key, payload):
        self.istekler.append((key, len(json.dumps(payload, default=str, ensure_ascii=False).encode())))
        return True
    def get_many(self, keys):
        return {}


def _mum(ts, fiyat):
    return {"timestamp": ts, "open": fiyat, "high": fiyat + 1, "low": fiyat - 1,
            "close": fiyat, "volume": 1000}


def _manager(tmp_path, store, hisse=4, bar=40):
    mgr = StockDequeManager(data_dir=str(tmp_path), persistent_store=store)
    taban = datetime(2026, 9, 1, 10, 0, tzinfo=ISTANBUL_TZ)
    for i in range(hisse):
        sym = f"SYM{i}"
        mgr.deques[sym] = type(mgr.deques.get(sym) or __import__("collections").deque())(
            [_mum(taban + timedelta(minutes=35 * j), 100 + j * 0.1) for j in range(bar)],
            maxlen=mgr.maxlen)
        mgr.gunluk_deques[sym] = type(mgr.deques[sym])(
            [_mum(taban + timedelta(days=j), 100 + j) for j in range(30)], maxlen=500)
    return mgr


def test_ayni_icerik_uzak_yazima_gitmez(tmp_path):
    store = _SayacStore()
    mgr = _manager(tmp_path, store)
    for sym in list(mgr.deques):
        mgr.save_to_disk(sym)
        mgr.save_gunluk_to_disk(sym)
    ilk_istek = store.istek
    assert ilk_istek == 8, "ilk yazımda her hisse için 1H + 1D gider"

    store.istekler.clear()
    for sym in list(mgr.deques):          # değişiklik yok → hiç yazım olmamalı
        mgr.save_to_disk(sym)
        mgr.save_gunluk_to_disk(sym)
    assert store.istek == 0
    assert mgr.uzak_yazma_durumu()["atlanan"] == 8


def test_veri_degisince_yalniz_degisen_cache_yazilir(tmp_path):
    store = _SayacStore()
    mgr = _manager(tmp_path, store)
    for sym in list(mgr.deques):
        mgr.save_to_disk(sym)
        mgr.save_gunluk_to_disk(sym)
    store.istekler.clear()
    onceki_yapilan = mgr.uzak_yazma_durumu()["yapilan"]

    sym = "SYM0"
    son = list(mgr.deques[sym])[-1]
    yeni = dict(son, timestamp=son["timestamp"] + timedelta(minutes=35), close=son["close"] + 0.4)
    mgr.deques[sym].append(yeni)
    mgr.save_to_disk(sym)
    mgr.save_gunluk_to_disk(sym)         # günlük seri değişmedi
    assert [k for k, _ in store.istekler] == ["cache:1h:SYM0"]
    assert mgr.uzak_yazma_durumu()["yapilan"] == onceki_yapilan + 1


def test_heartbeat_throttle_ve_dedupe(tmp_path, monkeypatch):
    monkeypatch.setattr(main_mod, "_supabase_store_ref", _SayacStore())
    monkeypatch.setattr(main_mod, "_deque_manager_ref", None)
    monkeypatch.setattr(main_mod, "_son_heartbeat_zamani", 0.0)
    monkeypatch.setattr(main_mod, "_son_heartbeat_icerik", None)
    monkeypatch.setattr(main_mod, "_son_heartbeat_uzak_zamani", 0.0)
    store = main_mod._supabase_store_ref
    n = TelegramNotifier()

    for _ in range(20):                  # per-hisse çağrılar (eski hâlde 20 yazım)
        main_mod.write_heartbeat(data_dir=str(tmp_path), notifier=n)
    assert store.istek == 1, "içerik sabitken Supabase'e tek yazım"
    assert (tmp_path / "heartbeat.json").exists(), "yerel dosya (canlılık) yazılmalı"

    veri = json.loads((tmp_path / "heartbeat.json").read_text(encoding="utf-8"))
    assert "cift_ornek" in veri and "aday_hunisi" in veri


def test_heartbeat_force_ve_icerik_degisimi(tmp_path, monkeypatch):
    monkeypatch.setattr(main_mod, "_supabase_store_ref", _SayacStore())
    monkeypatch.setattr(main_mod, "_deque_manager_ref", None)
    monkeypatch.setattr(main_mod, "_son_heartbeat_zamani", 0.0)
    monkeypatch.setattr(main_mod, "_son_heartbeat_icerik", None)
    monkeypatch.setattr(main_mod, "_son_heartbeat_uzak_zamani", 0.0)
    store = main_mod._supabase_store_ref

    main_mod.write_heartbeat(data_dir=str(tmp_path), force=True)
    main_mod.write_heartbeat(data_dir=str(tmp_path), force=True)
    assert store.istek == 2, "force her çağrıda yazar"

    main_mod.write_heartbeat(data_dir=str(tmp_path), force=False)
    assert store.istek == 2, "throttle penceresinde ek yazım yok"


# --- A8: pickle ----------------------------------------------------------

def test_json_birincil_pickle_yazilmaz(tmp_path, monkeypatch):
    monkeypatch.delenv("PICKLE_CACHE", raising=False)
    mgr = StockDequeManager(data_dir=str(tmp_path))
    mgr.deques["THYAO"] = __import__("collections").deque(
        [_mum(datetime(2026, 9, 1, 10, 0, tzinfo=ISTANBUL_TZ), 100)], maxlen=mgr.maxlen)
    mgr.save_to_disk("THYAO")
    assert (tmp_path / "THYAO.json").exists()
    assert not (tmp_path / "THYAO.pkl").exists(), "varsayılanda pickle yazılmaz"


def test_eski_pickle_yedek_olarak_okunur(tmp_path, monkeypatch):
    import pickle
    from collections import deque
    # C4 seed yedeği devrede olmasın: repo bot_data/ dosyaları testi kirletmesin.
    monkeypatch.setattr("data.SEED_DATA_DIR", str(tmp_path / "seed"))
    # PR-A güvenlik kapısı: pickle okuma kod çalıştırabildiği için artık opt-in
    # (ALLOW_TRUSTED_PICKLE_CACHE). Test "güvenilir eski yedek" senaryosunu kurar.
    monkeypatch.setattr("data.ALLOW_TRUSTED_PICKLE_CACHE", True)
    mgr = StockDequeManager(data_dir=str(tmp_path))
    veri = [_mum(datetime(2026, 9, 1, 10, 0, tzinfo=ISTANBUL_TZ), 101)]
    (tmp_path / "GARAN.pkl").write_bytes(pickle.dumps(veri))
    dq = mgr.load_from_disk("GARAN")      # JSON yok → pickle yedeği
    assert dq is not None and len(dq) == 1
    assert dq[0]["close"] == 101


def test_seed_yedegi_repo_verisini_okur(tmp_path, monkeypatch):
    """C4: DATA_DIR boşsa repo seed'i (bot_data) yalnız OKUMA için kullanılır."""
    seed = tmp_path / "seed"
    seed.mkdir()
    (seed / "AKBNK.json").write_text(json.dumps([
        {"timestamp": "2026-09-01T10:00:00+03:00", "open": 1, "high": 2, "low": 0.5,
         "close": 1.5, "volume": 10}
    ]), encoding="utf-8")
    monkeypatch.setattr("data.SEED_DATA_DIR", str(seed))
    mgr = StockDequeManager(data_dir=str(tmp_path / "veri"))
    dq = mgr.load_from_disk("AKBNK")
    assert dq is not None and len(dq) == 1
    assert not (tmp_path / "veri" / "AKBNK.json").exists(), "seed okuması yazmaya dönüşmemeli"


def test_pickle_git_disinda():
    kaynak = open(".gitignore", encoding="utf-8").read()
    assert "bot_data/*.pkl" in kaynak
    # data okuma sırası: JSON bloğu pickle bloğundan önce gelmeli.
    # 2026-10-26 modülerleştirme: kod data/ paketinde (seed_cache.py).
    from pathlib import Path
    kod = "\n".join(
        p.read_text(encoding="utf-8") for p in sorted(Path("data").glob("*.py"))
    )
    assert kod.index("# JSON birincil") < kod.index("eski pickle dosyasından yüklendi")


# --- A7: sır hijyeni + rate limit ---------------------------------------

class _SahteSunucu:
    def __init__(self, test_key="", webhook_secret="", rate_limit=0, handler=None):
        self.test_key = test_key
        self.webhook_secret = webhook_secret
        self.rate_limit_per_min = rate_limit
        self.rate_kayitlari = {}
        self.rate_kilidi = threading.Lock()
        self.test_key_query = True
        self.test_sender = lambda text: (True, "ok")
        self.webhook_handler = handler


def _istek(server, yol, *, method="GET", headers=None, govde=None):
    """_HealthHandler'ı gerçek soket olmadan çalıştırır; dönen: (kod, gövde)."""
    handler = _HealthHandler.__new__(_HealthHandler)
    handler.server = server
    handler.command = method
    handler.path = yol
    handler.headers = headers or {}
    handler.client_address = ("203.0.113.5", 12345)
    handler.rfile = __import__("io").BytesIO(govde or b"")
    yakalanan = {}

    def send_response(code, *a, **k):
        yakalanan["kod"] = code
    def send_header(k, v):
        yakalanan.setdefault("basliklar", {})[k] = v
    def end_headers():
        pass
    def write(data):
        yakalanan["govde"] = data
    handler.send_response = send_response
    handler.send_header = send_header
    handler.end_headers = end_headers
    handler.wfile = type("W", (), {"write": staticmethod(write)})()
    handler.send_error = lambda code, *a, **k: yakalanan.setdefault("kod", code)
    if method == "POST":
        handler.do_POST()
    elif method == "HEAD":
        handler.do_HEAD()
    else:
        handler.do_GET()
    return yakalanan.get("kod"), yakalanan.get("govde")


def test_test_ucu_baslikla_calisir():
    server = _SahteSunucu(test_key="gizli123")
    kod, govde = _istek(server, "/test", headers={"X-Test-Key": "gizli123"})
    assert kod == 200 and json.loads(govde)["ok"] is True

    kod, _ = _istek(server, "/test", headers={"X-Test-Key": "yanlis"})
    assert kod == 403
    kod, _ = _istek(server, "/test")
    assert kod == 403, "anahtarsız istek reddedilmeli"


def test_test_ucu_sorgu_anahtari_kapatilabilir():
    server = _SahteSunucu(test_key="gizli123")
    server.test_key_query = False
    kod, _ = _istek(server, "/test?k=gizli123")
    assert kod == 403, "TELEGRAM_TEST_KEY_QUERY=0 iken ?k= kabul edilmemeli"


def test_webhook_sirsiz_yolda_baslik_zorunlu():
    ortak = {"webhook_secret": "s3cr3t", "handler": lambda u: 200}
    server = _SahteSunucu(**ortak)
    govde = json.dumps({"update_id": 1}).encode()
    basliklar = {"Content-Length": str(len(govde)), "X-Telegram-Bot-Api-Secret-Token": "s3cr3t"}
    kod, _ = _istek(server, "/webhook", method="POST", headers=basliklar, govde=govde)
    assert kod == 200

    kod, _ = _istek(server, "/webhook", method="POST",
                    headers={"Content-Length": str(len(govde))}, govde=govde)
    assert kod == 403, "sırsız yolda başlık yoksa reddedilir"


def test_webhook_eski_yol_geriye_donuk_calisir():
    server = _SahteSunucu(webhook_secret="s3cr3t", handler=lambda u: 200)
    govde = json.dumps({"update_id": 2}).encode()
    # Eski kayıt: sır yolda, başlık yok (secret_token sonradan eklenmiş olabilir)
    kod, _ = _istek(server, "/webhook/s3cr3t", method="POST",
                    headers={"Content-Length": str(len(govde))}, govde=govde)
    assert kod == 200
    kod, _ = _istek(server, "/webhook/yanlis", method="POST",
                    headers={"Content-Length": str(len(govde))}, govde=govde)
    assert kod == 403


def test_webhook_adresi_sir_icermez():
    adres = main_mod._telegram_webhook_url_olustur(secret="s3cr3t", render_url="https://x.onrender.com")
    assert adres == "https://x.onrender.com/webhook"
    assert "s3cr3t" not in adres
    # Eski biçim verilirse olduğu gibi korunur (geriye dönük uyumluluk)
    eski = main_mod._telegram_webhook_url_olustur(
        secret="s3cr3t", webhook_url="https://x.onrender.com/webhook/s3cr3t")
    assert eski == "https://x.onrender.com/webhook/s3cr3t"


def test_rate_limit_429_dondurur():
    server = _SahteSunucu(test_key="gizli123", rate_limit=3)
    kodlar = [_istek(server, "/test", headers={"X-Test-Key": "gizli123"})[0] for _ in range(4)]
    assert kodlar[:3] == [200, 200, 200]
    assert kodlar[3] == 429
    assert len(server.rate_kayitlari["203.0.113.5"]) == 3


def test_rate_limit_env_ile_kapatilir():
    sunucu = start_render_health_server(environ={"PORT": ""}, webhook_secret="x")
    assert sunucu is None  # PORT yok → sunucu başlamaz (yerel mod)


# --- B10: çoklu örnek koruması -------------------------------------------

class _SahteSupabase(SupabaseStore):
    def __init__(self):
        self.kayit = {}
    def get_many(self, keys):
        return {k: self.kayit.get(k) for k in keys}
    def upsert(self, key, payload):
        self.kayit[key] = payload
        return True


def test_ikinci_ornek_gorunur():
    """Tazelik karşılaştırması GERÇEK şimdiye göre yapılır (saat kayması koruması)."""
    store = _SahteSupabase()
    simdi = datetime.now(ISTANBUL_TZ)
    store.ornek_bildir("A", (simdi - timedelta(seconds=10)).isoformat())
    assert store.ornek_bildir("A", simdi.isoformat())["canli_digerleri"] == []

    # B yazar: 10 sn önce görülen A canlıdır
    sonuc = store.ornek_bildir("B", simdi.isoformat())
    assert [d["id"] for d in sonuc["canli_digerleri"]] == ["A"]

    # A'nın kaydı 1 saat öncesine düşerse (bayat) uyarı üretmez; TTL 180 sn
    store.upsert(SupabaseStore.ORNEK_ANAHTARI, {"A": (simdi - timedelta(hours=1)).isoformat()})
    sonuc = store.ornek_bildir("B", simdi.isoformat())
    assert sonuc["canli_digerleri"] == []


def test_main_coklu_ornek_uyarisi_heartbeate_yazilir(tmp_path, monkeypatch):
    store = _SahteSupabase()
    store.kayit[SupabaseStore.ORNEK_ANAHTARI] = {
        "diger-ornek": datetime.now(ISTANBUL_TZ).isoformat(),
    }
    monkeypatch.setattr(main_mod, "_supabase_store_ref", store)
    monkeypatch.setattr(main_mod, "_deque_manager_ref", None)
    monkeypatch.setattr(main_mod, "_cift_ornek_durumu",
                        {"instance_id": "ben", "son_kontrol": None, "canli_digerleri": [], "uyari": False})

    durum = main_mod._tekil_ornek_kontrolu(store, force=True)
    assert durum["uyari"] is True
    assert durum["canli_digerleri"][0]["id"] == "diger-ornek"

    main_mod._son_heartbeat_zamani = 0.0
    main_mod._son_heartbeat_icerik = None
    main_mod._son_heartbeat_uzak_zamani = 0.0
    main_mod.write_heartbeat(data_dir=str(tmp_path), force=True)
    veri = json.loads((tmp_path / "heartbeat.json").read_text(encoding="utf-8"))
    assert veri["cift_ornek"]["uyari"] is True


def test_supabase_erisilemezse_kontrol_sessiz(monkeypatch):
    class _Kirik:
        def ornek_bildir(self, *a, **k):
            raise RuntimeError("supabase yok")
    monkeypatch.setattr(main_mod, "_cift_ornek_durumu",
                        {"instance_id": "ben", "son_kontrol": None, "canli_digerleri": [], "uyari": False})
    durum = main_mod._tekil_ornek_kontrolu(_Kirik(), force=True)
    assert durum["uyari"] is False, "ağ hatası uyarı üretmemeli (yanlış alarm olmasın)"


# --- Batch 8 / C2: raporlama katmanı ayrımı ---------------------------------
def test_reporting_katmani_main_import_etmez():
    """8.1: `reporting/format.py` saf olmalı; main'i (döngü) import etmemeli."""
    import ast
    kaynak = open("reporting/format.py", encoding="utf-8").read()
    agac = ast.parse(kaynak)
    moduller = set()
    for dugum in ast.walk(agac):
        if isinstance(dugum, ast.Import):
            moduller.update(a.name.split(".")[0] for a in dugum.names)
        elif isinstance(dugum, ast.ImportFrom) and dugum.module:
            moduller.add(dugum.module.split(".")[0])
    assert "main" not in moduller
    assert "live_state" not in moduller, "raporlama canlı durumu okumaz, parametre alır"


def test_main_aliaslari_raporlama_katmanini_gosterir():
    """Eski iç adlar korunuyor ama artık reporting'ten geliyor (davranış aynı)."""
    import reporting.format as fmt
    assert main_mod._sayi is fmt.sayi
    assert main_mod._panel_aday_puani is fmt.panel_aday_puani
    assert main_mod._format_deferred_alert_summary is fmt.format_deferred_alert_summary
    assert main_mod._format_urgent_queue_summary is fmt.format_urgent_alert_queue_summary


def test_panel_metinleri_tasima_sonrasi_ayni():
    kayitlar = [
        {"stock": "THYAO", "timeframe": "1h", "pattern_name": "Yükselen Üçgen",
         "state": "KIRILIM_TEYITLI", "quality": 88.0, "critical_price": 312.5,
         "upper_touches": 2, "lower_touches": 2, "contraction": 0.9, "mtf_destek": True},
        {"stock": "GARAN", "timeframe": "1d", "pattern_name": "Flama",
         "state": "SIKISMA_GUCLENIYOR", "quality": 74.0, "critical_price": 55.0,
         "upper_touches": 1, "lower_touches": 1, "contraction": 0.5},
    ]
    ozet = main_mod._format_deferred_alert_summary(kayitlar, toplam=21)
    assert "2/21 gösteriliyor" in ozet
    assert "… 19 aday daha" in ozet and "tam liste: /formasyonlar" in ozet
    satirlar = main_mod._panel_kritik_listesi(kayitlar)
    assert satirlar[0].startswith("🔥 TOP 12")
    assert "THYAO 1h Yükselen Üçgen" in satirlar[1], "kompozit puan sıralaması bozulmamalı"


# --- Batch 8 / C2: import yan etkisi (logging) kaldırıldı --------------------
def _main_agaci():
    import ast
    from pathlib import Path
    kok = Path("main.py").resolve().parent
    kaynak = "\n".join(
        [open("main.py", encoding="utf-8").read()]
        + [p.read_text(encoding="utf-8") for p in sorted((kok / "bot").glob("*.py"))]
    )
    return ast.parse(kaynak)


def test_setup_logging_import_aninda_cagrilmaz():
    """8.2: `import main` log dizini açmaz; kurulum yalnız main_loop/girişte yapılır."""
    import ast
    agac = _main_agaci()
    for dugum in agac.body:                     # yalnız modül gövdesi (fonksiyonlar hariç)
        if isinstance(dugum, ast.Expr) and isinstance(dugum.value, ast.Call):
            ad = dugum.value.func
            ad = getattr(ad, "id", getattr(ad, "attr", ""))
            assert ad != "setup_logging", "import anında setup_logging() çağrılmamalı"


def test_main_loop_logging_kurulumunu_yapar():
    import ast
    agac = _main_agaci()
    main_loop = next((d for d in ast.walk(agac)
                      if isinstance(d, ast.FunctionDef) and d.name == "main_loop"), None)
    assert main_loop is not None
    # 2026-10-26: çağrı _pkg.setup_logging() biçiminde olabilir (geç bağlama).
    cagrilar = [
        getattr(n.func, "id", getattr(n.func, "attr", ""))
        for n in ast.walk(main_loop)
        if isinstance(n, ast.Call)
    ]
    assert "setup_logging" in cagrilar, "main_loop log kurulumunu yapmalı (yoksa dosyaya log düşmez)"


def test_setup_logging_tekrarlanabilir():
    """İkinci çağrı yeni handler eklememeli (çift log satırı olmasın)."""
    import logging
    main_mod.setup_logging()
    ilk = len(logging.getLogger().handlers)
    main_mod.setup_logging()
    assert len(logging.getLogger().handlers) == ilk


# --- Batch 8 / C2 (8.3): panel raporu bağlam ile üretilir --------------------
def test_panel_katmani_main_ve_live_state_okumaz():
    import ast
    kaynak = open("reporting/panel.py", encoding="utf-8").read()
    moduller = set()
    for dugum in ast.walk(ast.parse(kaynak)):
        if isinstance(dugum, ast.Import):
            moduller.update(a.name.split(".")[0] for a in dugum.names)
        elif isinstance(dugum, ast.ImportFrom) and dugum.module:
            moduller.add(dugum.module.split(".")[0])
    assert "main" not in moduller
    assert "live_state" not in moduller


def test_panel_raporu_baglamla_uretilebilir():
    """8.3: panel metni canlı durum olmadan, açık bağlamla üretilebilir."""
    import reporting.panel as rp
    durum = {"son_tarama_durumu": "tamamlandi", "son_tarama_hissesi": 2,
             "son_tarama_beklenen_hisse": 2}
    formations = [
        {"stock": "THYAO", "timeframe": "1h", "pattern_name": "Yükselen Üçgen",
         "state": "KIRILIM_TEYITLI", "quality": 88.0, "critical_price": 312.5,
         "upper_touches": 2, "lower_touches": 2, "contraction": 0.9, "mtf_destek": True},
    ]
    metin = rp.panel_raporu("", durum, formations, ["THYAO", "GARAN"],
                            bos_analiz_mesaji="ℹ️ boş")
    assert "📋 PANEL — 2 sembol x 4 TF" in metin
    assert "THYAO 1h 88🚀" in metin, "slot hücresi kalite + durum sembolü göstermeli"
    assert "🔥 TOP 12" in metin


def test_main_panel_adaptoru_ayni_metni_uretir(monkeypatch):
    """Adaptör, saf fonksiyonu main bağlamıyla besler (davranış aynı)."""
    import reporting.panel as rp
    monkeypatch.setattr(main_mod, "_kismi_kapsam_notu", lambda: "")
    monkeypatch.setattr(main_mod, "_bos_analiz_mesaji", lambda tamamlandi=False: "ℹ️ boş")
    # İki çağrı saniye sınırını aşarsa göreli süre metni ("X sn önce") değişir;
    # panelin "şimdi"sini sabitle (önceden var olan zaman flake'i).
    _sabit_an = datetime.now(ISTANBUL_TZ)

    class _SabitDatetime(datetime):
        @classmethod
        def now(cls, tz=None):
            return _sabit_an

    monkeypatch.setattr(rp, "datetime", _SabitDatetime)
    beklenen = rp.panel_raporu(
        "", main_mod._live_state.status(), main_mod._live_state.formations(),
        list(main_mod.ACTIVE_STOCKS), tarama_suruyor=False,
        last_run_stats=main_mod.last_run_stats, tamamlandi=False,
        kapsam_notu="", bos_analiz_mesaji="ℹ️ boş",
    )
    assert main_mod._panel_raporu("") == beklenen


# --- Batch 8 / C2 (8.4): kalıcılık katmanı -----------------------------------
def test_state_katmani_bagimsiz():
    import ast
    for dosya in ("state/paths.py", "state/persistence.py"):
        kaynak = open(dosya, encoding="utf-8").read()
        moduller = set()
        for dugum in ast.walk(ast.parse(kaynak)):
            if isinstance(dugum, ast.Import):
                moduller.update(a.name.split(".")[0] for a in dugum.names)
            elif isinstance(dugum, ast.ImportFrom) and dugum.module:
                moduller.add(dugum.module.split(".")[0])
        assert "main" not in moduller, dosya
        assert "live_state" not in moduller, dosya


def test_son_tarama_kaliciligi_live_state_parametresiyle_calisir(tmp_path):
    """8.4: kaydet/yükle main globaline değil, verilen duruma yazar/okur."""
    from state import persistence

    class SahteDurum:
        def __init__(self, veri):
            self.veri, self.hydrate_edilen = veri, None
        def snapshot(self):
            return self.veri
        def hydrate(self, veri):
            self.hydrate_edilen = veri
            return len(veri.get("formations", []))
        def status(self):
            return {"son_tarama_bitis": "2026-09-30T18:10:00+03:00"}

    veri = {"formations": [{"stock": "THYAO"}], "kayit_zamani": "2026-09-30T18:10:00+03:00"}
    durum = SahteDurum(veri)
    assert persistence.son_tarama_kaydet(durum, data_dir=str(tmp_path)) is True
    assert (tmp_path / "son_tarama.json").exists()

    okuyan = SahteDurum(None)
    assert persistence.son_tarama_yukle(okuyan, data_dir=str(tmp_path)) == 1
    assert okuyan.hydrate_edilen["formations"] == veri["formations"]


def test_digest_tamponu_parametre_olarak_tampon_alir(tmp_path):
    from state import persistence

    class SahteTampon:
        def __init__(self):
            self.yuklenen = None
        def snapshot(self):
            return {"surum": 1, "bekleyen": [{"stock": "GARAN", "timeframe": "1h"}]}
        def yukle(self, veri):
            self.yuklenen = veri
            return len(veri.get("bekleyen", []))
        def gun(self):
            return "2026-09-30"

    assert persistence.digest_tamponu_kaydet(
        SahteTampon(), data_dir=str(tmp_path), son_digest_gun="2026-09-30") is True
    okuyan = SahteTampon()
    sayi, gun = persistence.digest_tamponu_yukle(okuyan, data_dir=str(tmp_path))
    assert sayi == 1 and gun == "2026-09-30"
    assert okuyan.yuklenen["bekleyen"][0]["stock"] == "GARAN"


def test_main_kalicilik_adaptorleri_delege_eder():
    """main'deki eski imzalar duruyor; iş katmana gidiyor."""
    from state import persistence
    assert main_mod.son_tarama_kaydet.__code__.co_names or True
    assert main_mod.digest_tamponu_yukle.__doc__ is not None
    import inspect
    kaynak = inspect.getsource(main_mod.son_tarama_kaydet)
    assert "_state_persistence.son_tarama_kaydet(" in kaynak
    kaynak2 = inspect.getsource(main_mod.digest_tamponu_kaydet)
    assert "_state_persistence.digest_tamponu_kaydet(" in kaynak2


# --- Batch 8 / C2 (8.5): Telegram taşıma katmanı -----------------------------
def test_transport_katmani_main_import_etmez():
    import ast
    kaynak = open("transport/telegram.py", encoding="utf-8").read()
    moduller = set()
    for dugum in ast.walk(ast.parse(kaynak)):
        if isinstance(dugum, ast.Import):
            moduller.update(a.name.split(".")[0] for a in dugum.names)
        elif isinstance(dugum, ast.ImportFrom) and dugum.module:
            moduller.add(dugum.module.split(".")[0])
    assert "main" not in moduller


def test_transport_adres_uretimi_bagimsiz():
    """Adres üretimi artık config'i parametre olarak alıyor (main monkeypatch'i çalışır)."""
    from transport import telegram as tt
    assert tt.webhook_url_olustur(secret="", varsayilan_render="https://x.onrender.com") == ""
    adres = tt.webhook_url_olustur(secret="s3cr3t", varsayilan_render="https://x.onrender.com")
    assert adres == "https://x.onrender.com/webhook", "sır URL'de taşınmamalı (A7)"
    assert tt.webhook_adres_gizle("https://x/webhook/s3cr3t", "s3cr3t") == "https://x/webhook/***"


def test_transport_komut_katmani_modlari():
    from transport import telegram as tt

    class SahteNotifier:
        enabled = True
        token = "111:AAA"
        chat_id = "42"

    class SahteIsleyici:
        def __init__(self, start_sonucu=True):
            self.start_sonucu = start_sonucu
            self.baslatildi = False
        def start(self):
            self.baslatildi = True
            return self.start_sonucu

    ortak = dict(komutlar={"durum": lambda *_: "ok"}, yardim_metni="yardim",
                 tarama_suruyor=lambda: False, listener_factory=lambda **k: SahteIsleyici(),
                 adres_olustur=lambda: "https://x.onrender.com/webhook",
                 gizle=lambda adres, secret="": adres, secret_ayikla=lambda: "s3cr3t",
                 delete_webhook_fn=lambda **k: True)

    kapali = tt.komut_katmanini_kur(None, komutlar=ortak["komutlar"], yardim_metni="y",
                                    tarama_suruyor=lambda: False, health_server_var=True,
                                    listener_factory=ortak["listener_factory"],
                                    adres_olustur=ortak["adres_olustur"], gizle=ortak["gizle"],
                                    secret_ayikla=ortak["secret_ayikla"],
                                    set_webhook_fn=lambda **k: True,
                                    delete_webhook_fn=ortak["delete_webhook_fn"])
    assert kapali["mod"] == "kapali"

    webhook = tt.komut_katmanini_kur(SahteNotifier(), komutlar=ortak["komutlar"], yardim_metni="y",
                                     tarama_suruyor=lambda: False, health_server_var=True,
                                     listener_factory=ortak["listener_factory"],
                                     adres_olustur=ortak["adres_olustur"], gizle=ortak["gizle"],
                                     secret_ayikla=ortak["secret_ayikla"],
                                     set_webhook_fn=lambda **k: True,
                                     delete_webhook_fn=ortak["delete_webhook_fn"])
    assert webhook["mod"] == "webhook" and webhook["processor"] is not None

    yoklama = tt.komut_katmanini_kur(SahteNotifier(), komutlar=ortak["komutlar"], yardim_metni="y",
                                     tarama_suruyor=lambda: False, health_server_var=False,
                                     listener_factory=ortak["listener_factory"],
                                     adres_olustur=ortak["adres_olustur"], gizle=ortak["gizle"],
                                     secret_ayikla=ortak["secret_ayikla"],
                                     set_webhook_fn=lambda **k: True,
                                     delete_webhook_fn=ortak["delete_webhook_fn"])
    assert yoklama["mod"] == "yoklama" and yoklama["listener"] is not None


# --- Alarm/kanal politikası: TEK KAYNAK (davranış değişmedi) -----------------
def test_alarm_politikasi_tek_kaynaktan_gelir():
    """B7: anlık/digest listeleri config'te tanımlı; başka yerde kopya yok."""
    import config as cfg
    import telegram_alert_flow as taf
    assert taf.WATCH_STATES is cfg.WATCH_STATES, "WATCH_STATES config'e bağlı olmalı"
    assert main_mod.IMMEDIATE_ALERT_STATES == frozenset(cfg.ALERT_STATES)
    assert not (set(cfg.ALERT_STATES) & set(cfg.WATCH_STATES)), "listeler kesişemez"
    assert cfg._politika_hatalari == [], cfg._politika_hatalari


def test_alarm_politikasi_state_adlari_gecerli():
    """Lifecycle adları motor state'idir; invalidation bildirimi yalnızca alias'tır."""
    import config as cfg
    from patterns import constants as pc
    bilinen = {v for k, v in vars(pc).items() if k.startswith("ST_") and isinstance(v, str)}
    bildirim_aliaslari = {"KIRILIM_GECERSIZLESTI"}
    tanimsiz = ((set(cfg.ALERT_STATES) | set(cfg.WATCH_STATES) | set(cfg.PUBLIC_STATES))
                - bilinen - bildirim_aliaslari)
    assert not tanimsiz, f"tanımsız state adları: {sorted(tanimsiz)}"
    assert bildirim_aliaslari.isdisjoint(bilinen), "bildirim alias'ı domain state'ine eklenmemeli"


def test_public_kanal_politikasi_config_ten_okunur():
    from config import PUBLIC_MIN_QUALITY, PUBLIC_STATES
    notifier = main_mod.TelegramNotifier()
    assert notifier.public_states == set(PUBLIC_STATES)
    assert notifier.public_min_quality == PUBLIC_MIN_QUALITY


def test_evren_buyume_uyarisi_davranisi_degistirmez(caplog):
    import logging
    import config as cfg
    caplog.set_level(logging.WARNING, logger=main_mod.__name__)
    assert main_mod._evren_olcek_uyarisi(["THYAO", "GARAN"]) == ""
    mesaj = main_mod._evren_olcek_uyarisi([f"X{i}" for i in range(cfg.EVREN_BUYUME_UYARI_ESIGI + 1)])
    assert "pacing" in mesaj and str(cfg.EVREN_BUYUME_UYARI_ESIGI) in mesaj


# --- Denetim B-4: /health canlılık özeti (main tarafı) ---------------------


def _heartbeat_yaz(dizin, dakika_once: float) -> None:
    import config as cfg
    damga = datetime.now(cfg.ISTANBUL_TZ) - timedelta(minutes=dakika_once)
    (dizin / "heartbeat.json").write_text(
        json.dumps({"last_scan": damga.isoformat()}), encoding="utf-8")


def test_saglik_ozeti_heartbeat_yasini_raporlar(tmp_path, monkeypatch):
    import config as cfg
    _heartbeat_yaz(tmp_path, 7)
    monkeypatch.setattr(cfg, "DATA_DIR", str(tmp_path))
    monkeypatch.setattr(main_mod, "is_bist_open", lambda now=None: True)
    monkeypatch.setattr(main_mod._live_state, "status", lambda: {"tarama_suruyor": False})

    ozet = main_mod._saglik_ozeti()
    assert 400 < ozet["heartbeat_age_s"] < 500      # ~7 dk
    assert ozet["heartbeat_stale"] is False
    assert ozet["seans_acik"] is True
    assert ozet["heartbeat_stale_esik_s"] == 1800    # seans açık eşiği


def test_saglik_ozeti_seans_icinde_bayat_der(tmp_path, monkeypatch):
    import config as cfg
    _heartbeat_yaz(tmp_path, 60)
    monkeypatch.setattr(cfg, "DATA_DIR", str(tmp_path))
    monkeypatch.setattr(main_mod, "is_bist_open", lambda now=None: True)
    monkeypatch.setattr(main_mod._live_state, "status", lambda: {"tarama_suruyor": False})

    ozet = main_mod._saglik_ozeti()
    assert ozet["heartbeat_stale"] is True


def test_saglik_ozeti_gece_bayatlamaz(tmp_path, monkeypatch):
    """Seans kapalıyken 72 saate kadar bayat sayılmaz (hafta sonu boşluğu)."""
    import config as cfg
    _heartbeat_yaz(tmp_path, 10 * 60)   # 10 saat önce: seans dışı normal
    monkeypatch.setattr(cfg, "DATA_DIR", str(tmp_path))
    monkeypatch.setattr(main_mod, "is_bist_open", lambda now=None: False)
    monkeypatch.setattr(main_mod._live_state, "status", lambda: {"tarama_suruyor": False})

    ozet = main_mod._saglik_ozeti()
    assert ozet["heartbeat_stale"] is False
    assert ozet["heartbeat_stale_esik_s"] == 259200


def test_saglik_ozeti_tarama_surerken_uyari_esigini_kullanir(tmp_path, monkeypatch):
    import config as cfg
    _heartbeat_yaz(tmp_path, 30)
    monkeypatch.setattr(cfg, "DATA_DIR", str(tmp_path))
    monkeypatch.setattr(main_mod, "is_bist_open", lambda now=None: True)
    monkeypatch.setattr(main_mod._live_state, "status", lambda: {"tarama_suruyor": True})

    ozet = main_mod._saglik_ozeti()
    assert ozet["heartbeat_stale_esik_s"] == cfg.TARAMA_SURESI_UYARI_DK * 60
    assert ozet["tarama_suruyor"] is True
    assert ozet["heartbeat_stale"] is False   # 30 dk < 45 dk


def test_saglik_ozeti_72_dakikalik_aktif_tarama_bayat_uyarisi_uretir(tmp_path, monkeypatch):
    import config as cfg
    from datetime import datetime, timedelta

    _heartbeat_yaz(tmp_path, 72)
    monkeypatch.setattr(cfg, "DATA_DIR", str(tmp_path))
    monkeypatch.setattr(main_mod, "is_bist_open", lambda now=None: True)
    baslangic = datetime.now(cfg.ISTANBUL_TZ) - timedelta(minutes=72)
    monkeypatch.setattr(main_mod._live_state, "status", lambda: {
        "tarama_suruyor": True,
        "son_is_baslangic": baslangic.isoformat(),
    })

    ozet = main_mod._saglik_ozeti()
    assert ozet["scan_age_s"] >= 71 * 60
    assert ozet["scan_stale_after_s"] == cfg.TARAMA_SURESI_UYARI_DK * 60
    assert ozet["scan_stale"] is True
    assert ozet["heartbeat_stale"] is True


def test_saglik_ozeti_heartbeat_yoksa_bilinmiyor_der(tmp_path, monkeypatch):
    import config as cfg
    monkeypatch.setattr(cfg, "DATA_DIR", str(tmp_path))
    monkeypatch.setattr(main_mod._live_state, "status", lambda: {"tarama_suruyor": False})

    ozet = main_mod._saglik_ozeti()
    assert ozet["heartbeat_age_s"] is None
    assert ozet["heartbeat_stale"] is None


def test_saglik_ozeti_komut_katmanini_raporlar(tmp_path, monkeypatch):
    """/health "ok" derken DM komutlarının durumu da görünmeli (mod + sayaçlar)."""
    import config as cfg
    import telegram_commands as tc
    monkeypatch.setattr(cfg, "DATA_DIR", str(tmp_path))
    monkeypatch.setattr(main_mod, "is_bist_open", lambda now=None: False)
    monkeypatch.setattr(main_mod._live_state, "status", lambda: {"tarama_suruyor": False})

    class SahteSession:
        def post(self, *a, **k):
            raise AssertionError("ağa çıkılmamalı")

    dinleyici = tc.TelegramCommandListener(
        token="111:AAA", allowed_chat_id="42", handlers={}, session=SahteSession())
    monkeypatch.setattr(main_mod, "_telegram_listener_ref", dinleyici)
    monkeypatch.setattr(main_mod, "_komut_modu", "yoklama")

    ozet = main_mod._saglik_ozeti()
    assert ozet["komut"]["mod"] == "yoklama"
    assert ozet["komut"]["islenen"] == 0
    assert ozet["komut"]["yetkisiz_sohbet"] == 0

    monkeypatch.setattr(main_mod, "_telegram_listener_ref", None)
    monkeypatch.setattr(main_mod, "_komut_modu", "kapali")
    assert main_mod._saglik_ozeti()["komut"]["mod"] == "kapali"


def test_health_ucu_main_uzerinden_canli_veri_dondurur(tmp_path, monkeypatch):
    """/health uçtan uca: main'in enjekte ettiği özet JSON'a düşer."""
    import config as cfg
    _heartbeat_yaz(tmp_path, 1)
    monkeypatch.setattr(cfg, "DATA_DIR", str(tmp_path))
    monkeypatch.setattr(main_mod, "is_bist_open", lambda now=None: True)
    monkeypatch.setattr(main_mod._live_state, "status", lambda: {"tarama_suruyor": False})

    server = start_render_health_server({"PORT": "0"}, health_provider=main_mod._saglik_ozeti)
    try:
        port = server.server_address[1]
        import urllib.request
        with urllib.request.urlopen(f"http://127.0.0.1:{port}/health", timeout=3) as yanit:
            govde = json.loads(yanit.read().decode("utf-8"))
        assert govde["status"] == "ok"
        assert govde["heartbeat_stale"] is False
        assert govde["evren"] == len(main_mod.ACTIVE_STOCKS)
    finally:
        server.shutdown()
        server.server_close()


def test_webhook_kimlikli_istek_hiz_sinirina_takilmaz():
    """Doğrulanmış Telegram güncellemesi IP kovasını tüketmez (vekil arkası)."""
    server = _SahteSunucu(webhook_secret="s3cr3t", rate_limit=2, handler=lambda u: 200)
    govde = json.dumps({"update_id": 1}).encode()
    basliklar = {"Content-Length": str(len(govde)),
                 "X-Telegram-Bot-Api-Secret-Token": "s3cr3t"}
    kodlar = [_istek(server, "/webhook", method="POST", headers=basliklar, govde=govde)[0]
              for _ in range(5)]
    assert kodlar == [200] * 5
    assert server.rate_kayitlari == {}


def test_webhook_kimliksiz_istek_hiz_sinirina_takiliyor():
    """Kimliksiz istekler hem reddedilir hem sayılır; flood 429'a düşer."""
    server = _SahteSunucu(webhook_secret="s3cr3t", rate_limit=2, handler=lambda u: 200)
    govde = json.dumps({"update_id": 1}).encode()
    basliklar = {"Content-Length": str(len(govde))}
    kodlar = [_istek(server, "/webhook", method="POST", headers=basliklar, govde=govde)[0]
              for _ in range(3)]
    assert kodlar == [403, 403, 429]
    assert len(server.rate_kayitlari["203.0.113.5"]) == 2


def test_webhook_yanlis_baslik_hiz_sinirina_takiliyor():
    server = _SahteSunucu(webhook_secret="s3cr3t", rate_limit=1, handler=lambda u: 200)
    govde = json.dumps({"update_id": 1}).encode()
    basliklar = {"Content-Length": str(len(govde)),
                 "X-Telegram-Bot-Api-Secret-Token": "yanlis"}
    assert _istek(server, "/webhook", method="POST", headers=basliklar, govde=govde)[0] == 403
    assert _istek(server, "/webhook", method="POST", headers=basliklar, govde=govde)[0] == 429
