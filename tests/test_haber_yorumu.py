"""Tekniksiz KAP + web gündem AI yorumu (`/haber [SEMBOL]`) testleri."""
from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

import acilis_metinleri
import config
import telegram_commands
import telegram_menu
from bot import commands as bot_commands
from kap import CompanyEntry, DisclosureStub, make_candidate, open_archive
from kap.runtime import kap_haber_baglami_topla
from market_commentary.haber import (
    format_haber_message,
    generate_haber_commentary,
    parse_haber_target,
    search_haber_web_news,
)
from telegram_commands import ArkaPlanYaniti


class _SahteSearcher:
    def __init__(self, rows_by_kind=None, *, fail_once: bool = False):
        self.rows_by_kind = rows_by_kind or {}
        self.fail_once = fail_once
        self.calls: list[dict] = []

    def search(self, query, *, max_results=3, category=None, include_domains=None,
               start_published_date=None, end_published_date=None):
        self.calls.append({
            "query": query,
            "max_results": max_results,
            "category": category,
            "include_domains": tuple(include_domains) if include_domains else None,
            "start": start_published_date,
            "end": end_published_date,
        })
        if self.fail_once and len(self.calls) == 1:
            raise RuntimeError("boom")
        key = "kap" if include_domains else "news"
        return list(self.rows_by_kind.get(key, []))


class _SahteRouter:
    def __init__(self, reply_text: str, *, ok: bool = True):
        self.providers = ("fake",)
        self.reply_text = reply_text
        self.ok = ok
        self.calls: list[dict] = []

    def ask(self, prompt, *, system="", **kwargs):
        self.calls.append({"prompt": prompt, "system": system, "kwargs": kwargs})
        return SimpleNamespace(ok=self.ok, text=self.reply_text, provider="fake", model="fake-1")


def _kap_ekle(db_path, *, index: int, ticker: str, pub_utc: datetime, quote: str,
              scan_at: datetime | None = None, companies: list[CompanyEntry] | None = None) -> None:
    stub = DisclosureStub(
        index=index,
        published_at=pub_utc,
        title=ticker,
        subject="Özel Durum Açıklaması (Genel)",
        summary=quote,
        disclosure_class="ODA",
        tickers=(ticker,),
        member_oid=f"oid-{ticker.lower()}",
        minute_precision=False,
    )
    cand = make_candidate(stub, ticker=ticker)
    with open_archive(db_path, writable=True) as archive:
        if companies:
            archive.save_companies(companies, updated_at=pub_utc)
        status = archive.record(
            cand,
            origin="kap_arsiv",
            known_at=pub_utc + timedelta(minutes=2),
            topic="sirket_aciklamasi",
            quote=quote,
        )
        assert status == "hazir"
        if scan_at is not None:
            archive.record_scan(scan_at, origin="kap_arsiv")


def test_parse_haber_target():
    assert parse_haber_target("") == (None, None)
    assert parse_haber_target("   ") == (None, None)
    assert parse_haber_target("thyao.is") == ("THYAO", None)
    assert parse_haber_target("MGROS") == ("MGROS", None)

    sym, err = parse_haber_target("XU100")
    assert sym is None and err and "/piyasa" in err

    sym2, err2 = parse_haber_target("XAUUSD")
    assert sym2 is None and err2 and "/piyasa" in err2

    for bad in ("THYAO 4s", "1234", "A", "THY@O", "ŞİŞE"):
        s, e = parse_haber_target(bad)
        assert s is None and e and "Kullanım: /haber" in e


def test_kap_haber_baglami_coklu_ve_evren_siniri(tmp_path, monkeypatch):
    db_path = tmp_path / "kap_arsiv.sqlite"
    simdi = datetime(2026, 12, 6, 12, 0, tzinfo=timezone.utc)
    monkeypatch.setattr(config, "KAP_BAGLAM_AKTIF", True)

    _kap_ekle(
        db_path,
        index=950001,
        ticker="THYAO",
        pub_utc=simdi - timedelta(days=2),
        quote="Yeni dış hat uçuş planlaması duyuruldu.",
        companies=[
            CompanyEntry(ticker="THYAO", oid="oid-thyao", title="TÜRK HAVA YOLLARI A.O."),
            CompanyEntry(ticker="MGROS", oid="oid-mgros", title="MİGROS TİCARET A.Ş."),
        ],
    )
    _kap_ekle(
        db_path,
        index=950002,
        ticker="THYAO",
        pub_utc=simdi - timedelta(hours=3),
        quote="Bakım tesisinin kapasite artışı tamamlandı.",
    )
    # Gelecek bildirim nedensellik gereği dışlanmalı.
    _kap_ekle(
        db_path,
        index=950003,
        ticker="THYAO",
        pub_utc=simdi + timedelta(hours=1),
        quote="Kesit sonrası bildirim.",
    )
    _kap_ekle(
        db_path,
        index=950004,
        ticker="ASELS",
        pub_utc=simdi - timedelta(hours=5),
        quote="Ar-Ge merkezi yatırımı devreye alındı.",
        scan_at=simdi - timedelta(minutes=1),
    )

    tek = kap_haber_baglami_topla("THYAO", now=simdi, evren=["THYAO", "ASELS"], arsiv_yolu=db_path)
    assert tek["status"] == "ok"
    assert tek["company_title"] == "TÜRK HAVA YOLLARI A.O."
    assert [it["source_id"] for it in tek["items"]] == ["K1", "K2"]
    assert "kapasite artışı" in tek["items"][0]["snippet"]
    assert all("Kesit sonrası" not in it["snippet"] for it in tek["items"])
    assert tek["items"][0]["url"] == "https://www.kap.org.tr/tr/Bildirim/950002"

    # Genel mod: max_per_ticker=1 ile THYAO 1, ASELS 1 kayıt döner.
    genel = kap_haber_baglami_topla(
        None, now=simdi, evren=["THYAO", "ASELS"], arsiv_yolu=db_path, max_per_ticker=1
    )
    assert genel["status"] == "ok"
    assert [it["ticker"] for it in genel["items"]] == ["THYAO", "ASELS"]


def test_haber_tek_hisse_tekniksiz_ve_url_tekillestirme(tmp_path, monkeypatch):
    db_path = tmp_path / "kap_arsiv.sqlite"
    simdi = datetime(2026, 12, 6, 12, 0, tzinfo=timezone.utc)
    monkeypatch.setattr(config, "KAP_BAGLAM_AKTIF", True)

    _kap_ekle(
        db_path,
        index=960001,
        ticker="THYAO",
        pub_utc=simdi - timedelta(hours=4),
        quote="Kargo filosuna iki yeni uçak eklendi.",
        scan_at=simdi - timedelta(minutes=1),
        companies=[CompanyEntry(ticker="THYAO", oid="oid-thyao", title="TÜRK HAVA YOLLARI A.O.")],
    )

    searcher = _SahteSearcher({
        "news": [
            # Yerel KAP ile aynı URL -> elenmeli.
            {
                "title": "KAP Kopyası",
                "url": "https://www.kap.org.tr/tr/Bildirim/960001",
                "snippet": "Aynı bildirim.",
                "published_at": (simdi - timedelta(hours=4)).isoformat(),
            },
            # Aynı haberin UTM'li kopyası -> tekilleşmeli.
            {
                "title": "Havacılıkta yolcu talebi yükseldi",
                "url": "https://example.com/haber/thyao-talep",
                "snippet": "Son çeyrekte dış hat yolcu sayısında artış raporlandı.",
                "published_at": (simdi - timedelta(hours=2)).isoformat(),
            },
            {
                "title": "Havacılıkta yolcu talebi yükseldi (kopya)",
                "url": "https://example.com/haber/thyao-talep?utm_source=rss",
                "snippet": "Aynı haberin kopyası.",
                "published_at": (simdi - timedelta(hours=2)).isoformat(),
            },
            # Gelecek tarihli haber -> elenmeli.
            {
                "title": "Gelecek haber",
                "url": "https://example.com/haber/gelecek",
                "snippet": "Yarın yayınlandı.",
                "published_at": (simdi + timedelta(hours=3)).isoformat(),
            },
        ]
    })
    router = _SahteRouter(
        "## ÖNE ÇIKAN KAP\nKargo filosuna yeni uçaklar eklendi [K1].\n\n"
        "## WEB VE SEKTÖR GÜNDEMİ\nDış hat yolcu talebinde artış bildirildi [N1].\n\n"
        "## GENEL DEĞERLENDİRME\nOperasyonel kapasite büyümesi ve talep gündemi paralel [K1][N1].\n\n"
        "## İZLENECEK BAŞLIKLAR / RİSK\nYakıt maliyetleri ve kapasite kullanım oranı izlenebilir."
    )

    sonuc = generate_haber_commentary(
        "thyao.is",
        as_of=simdi,
        universe=["THYAO", "ASELS"],
        arsiv_yolu=db_path,
        searcher=searcher,
        router=router,
    )
    assert sonuc["ok"] is True
    # Yerel KAP zaten dolu olduğundan fazladan kap.org.tr web sorgusu atılmaz.
    assert all(c["include_domains"] is None for c in searcher.calls)
    assert any("TÜRK HAVA YOLLARI" in c["query"] for c in searcher.calls)
    # Prompt teknik veri içermez.
    prompt_str = router.calls[0]["prompt"]
    assert '"teknik_veri_dahil_mi":false' in prompt_str
    for yasak in ('"ohlcv"', '"rsi"', '"ema_20"', '"atr"'):
        assert yasak not in prompt_str.lower()

    report = sonuc["report"]
    assert len(report["web"]["results"]) == 1  # duplicate + KAP copy + future filtered
    msg = format_haber_message(report)
    assert "🗞 HABER & KAP YORUMU · THYAO (TÜRK HAVA YOLLARI)" in msg
    assert "Tekniksiz" in msg
    assert "[K1]" in msg and "[N1]" in msg
    assert "https://www.kap.org.tr/tr/Bildirim/960001" in msg
    assert "https://example.com/haber/thyao-talep" in msg
    assert "Teknik veri içermez · yatırım tavsiyesi değildir" in msg


def test_haber_evren_disi_hisse_kap_domain_arar(tmp_path, monkeypatch):
    db_path = tmp_path / "kap_arsiv.sqlite"
    simdi = datetime(2026, 12, 6, 12, 0, tzinfo=timezone.utc)
    monkeypatch.setattr(config, "KAP_BAGLAM_AKTIF", True)
    _kap_ekle(
        db_path,
        index=970001,
        ticker="THYAO",
        pub_utc=simdi - timedelta(hours=3),
        quote="Genel açıklama.",
        scan_at=simdi - timedelta(minutes=1),
        companies=[CompanyEntry(ticker="MGROS", oid="oid-mgros", title="MİGROS TİCARET A.Ş.")],
    )

    searcher = _SahteSearcher({
        "kap": [{
            "title": "MGROS Mağaza Açılışları",
            "url": "https://www.kap.org.tr/tr/Bildirim/888111",
            "snippet": "Kasım ayında 24 yeni mağaza açılmıştır.",
            "published_at": (simdi - timedelta(days=1)).isoformat(),
        }],
        "news": [{
            "title": "Gıda perakendesinde yıl sonu görünümü",
            "url": "https://example.com/mgros-gundem",
            "snippet": "Sektörde mağaza genişlemeleri sürüyor.",
            "published_at": None,  # doğrulanmamış tarih etiketi test edilir
        }],
    })
    router = _SahteRouter(
        "## ÖNE ÇIKAN KAP\nYeni mağaza açılışları açıklandı [N1].\n\n"
        "## WEB VE SEKTÖR GÜNDEMİ\nTarihi doğrulanmamış haberde genişleme not ediliyor [N2].\n\n"
        "## GENEL DEĞERLENDİRME\nResmî bildirim odaklı nötr görünüm [N1].\n\n"
        "## İZLENECEK BAŞLIKLAR / RİSK\nGıda enflasyonu ve marj baskısı."
    )

    sonuc = generate_haber_commentary(
        "MGROS",
        as_of=simdi,
        universe=["THYAO", "ASELS"],  # MGROS evren dışı!
        arsiv_yolu=db_path,
        searcher=searcher,
        router=router,
    )
    assert sonuc["ok"] is True
    assert any(c["include_domains"] == ("kap.org.tr",) for c in searcher.calls)
    assert any("MİGROS TİCARET" in c["query"] for c in searcher.calls)
    msg = format_haber_message(sonuc["report"])
    assert "Takip evreni dışı hisse" in msg
    assert "KAP alan adı (AI adayı)" in msg
    assert "tarih doğrulanmadı" in msg


def test_haber_bos_kanitta_ai_cagirmaz_ve_web_yoksa_kap_ile_calisir(tmp_path, monkeypatch):
    db_path = tmp_path / "kap_arsiv.sqlite"
    simdi = datetime(2026, 12, 6, 12, 0, tzinfo=timezone.utc)
    monkeypatch.setattr(config, "KAP_BAGLAM_AKTIF", True)

    router = _SahteRouter("Yorum [K1]")
    # Ne arşiv var ne AI_WRAPPER_API_KEY -> AI çağrısı 0 olmalı.
    bos = generate_haber_commentary(
        "", as_of=simdi, universe=["THYAO"], arsiv_yolu=db_path, wrapper_api_key="", router=router
    )
    assert bos["ok"] is True
    assert bos["report"]["no_evidence"] is True
    assert len(router.calls) == 0
    bos_msg = format_haber_message(bos["report"])
    assert "ek AI sentezi yapılmadı" in bos_msg
    assert "AI_WRAPPER_API_KEY" in bos_msg

    # Yerel KAP var ama AI_WRAPPER_API_KEY yok -> yalnızca yerel KAP ile AI yorumu üretir!
    _kap_ekle(
        db_path,
        index=980001,
        ticker="ASELS",
        pub_utc=simdi - timedelta(hours=2),
        quote="Yeni üretim tesisi devreye alındı.",
        scan_at=simdi - timedelta(minutes=1),
    )
    kap_only = generate_haber_commentary(
        "", as_of=simdi, universe=["ASELS"], arsiv_yolu=db_path, wrapper_api_key="", router=router
    )
    assert kap_only["ok"] is True
    assert kap_only["report"]["no_evidence"] is False
    assert len(router.calls) == 1
    msg = format_haber_message(kap_only["report"])
    assert "GENEL BIST HABER & KAP GÜNDEMİ" in msg
    assert "ApiWrapper web yapılandırılmadı" in msg
    assert "[K1]" in msg


def test_haber_atif_dogrulama_ve_kismi_web_hatasi(tmp_path, monkeypatch):
    db_path = tmp_path / "kap_arsiv.sqlite"
    simdi = datetime(2026, 12, 6, 12, 0, tzinfo=timezone.utc)
    monkeypatch.setattr(config, "KAP_BAGLAM_AKTIF", True)
    _kap_ekle(
        db_path,
        index=990001,
        ticker="THYAO",
        pub_utc=simdi - timedelta(hours=2),
        quote="Yeni anlaşma duyuruldu.",
        scan_at=simdi - timedelta(minutes=1),
    )

    # Kısmi web hatası: bir sorgu patlasa da diğeri geçer -> partial.
    searcher = _SahteSearcher(
        {"news": [{
            "title": "THYAO gündem",
            "url": "https://example.com/ok",
            "snippet": "Kısa özet.",
            "published_at": (simdi - timedelta(hours=1)).isoformat(),
        }]},
        fail_once=True,
    )
    web = search_haber_web_news("THYAO", as_of=simdi, searcher=searcher)
    assert web["status"] == "partial"

    # Bilinmeyen atıf reddedilir.
    bad_cite = generate_haber_commentary(
        "THYAO", as_of=simdi, universe=["THYAO"], arsiv_yolu=db_path,
        wrapper_api_key="", router=_SahteRouter("Özet [N99]."),
    )
    assert bad_cite["ok"] is False and bad_cite["reason"] == "validation:unknown_citation"

    # Atıfsız yanıt reddedilir.
    no_cite = generate_haber_commentary(
        "THYAO", as_of=simdi, universe=["THYAO"], arsiv_yolu=db_path,
        wrapper_api_key="", router=_SahteRouter("Kaynak vermeden yazılmış yorum."),
    )
    assert no_cite["ok"] is False and no_cite["reason"] == "validation:missing_citations"

    # Aşırı uzun yanıt reddedilir.
    too_long = generate_haber_commentary(
        "THYAO", as_of=simdi, universe=["THYAO"], arsiv_yolu=db_path,
        wrapper_api_key="", router=_SahteRouter("x" * 2500 + " [K1]"),
    )
    assert too_long["ok"] is False and too_long["reason"] == "validation:response_too_long"
    # JSON serileştirilebilirlik (debug/log güvenliği)
    assert json.dumps(web, ensure_ascii=False)


def test_haber_komutu_dm_izolasyonu_ve_arka_plan_yaniti(monkeypatch):
    assert "haber" in telegram_commands.DM_ONLY_KOMUTLARI
    assert "haber" in bot_commands.TELEGRAM_KOMUTLARI
    assert bot_commands.TELEGRAM_KOMUTLARI["haber"] in bot_commands._DM_ONLY_KOMUT_ISLEYICILERI

    assert "haber" in {k for k, _ in acilis_metinleri.DM_KOMUT_MENUSU}
    assert "haber" not in {k for k, _ in acilis_metinleri.PUBLIC_ADMIN_KOMUT_MENUSU}
    assert "haber" not in {k for k, _ in acilis_metinleri.VARSAYILAN_KOMUT_MENUSU}

    assert "haber" in {c for _, c in telegram_menu.MENU_BUTONLARI_DM}
    assert "haber" in telegram_menu.MENU_BOLUMLERI["asistan"][1]
    assert "haber" not in {c for _, c in telegram_menu.MENU_BUTONLARI_PUBLIC}

    monkeypatch.setattr(bot_commands._pkg, "PUBLIC_COMMAND_EXTRA", ["haber"], raising=False)
    assert "haber" not in bot_commands._public_komut_adlari()

    # Geçersiz/endeks argümanında senkron uyarı döner.
    assert "/piyasa" in bot_commands._komut_haber("XU100")

    # AI + DM açıkken ArkaPlanYaniti döner.
    import ai_prompt.service as ai_svc
    monkeypatch.setattr(ai_svc, "is_ai_configured", lambda: True)
    monkeypatch.setattr(config, "KAP_BAGLAM_AKTIF", True)
    monkeypatch.setattr(bot_commands._pkg, "_notifier_ref", SimpleNamespace(enabled=True, send_text=lambda _t: True))
    yanit = bot_commands._komut_haber("MGROS")
    assert isinstance(yanit, ArkaPlanYaniti)
    assert "MGROS" in yanit
