"""Sade KAP DM araçları (`/kap` + DM alarm ipucu) ve sektör yoğunluğu testleri."""
from __future__ import annotations

from datetime import datetime, timedelta, timezone

import acilis_metinleri
import config
import telegram_commands
import telegram_menu
from bot import commands as bot_commands
from kap import DisclosureStub, make_candidate, open_archive
from kap.runtime import kap_alarm_ipucu, kap_ipucu_ekle, kap_komut_yaniti
from reporting.bolgeler import sektor_yogunluk_satiri
from reporting.panel import panel_raporu
from reporting.sakin import SATIR_TAVANI, gun_sonu_sakin, gunluk_ozet_sakin


def _kayit_ekle(db_path, *, index: int, ticker: str, pub_utc: datetime, quote: str,
                topic: str = "sirket_aciklamasi", origin: str = "kap_arsiv",
                scan_at: datetime | None = None) -> None:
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
        status = archive.record(
            cand,
            origin=origin,
            known_at=pub_utc + timedelta(minutes=2),
            topic=topic,
            quote=quote,
        )
        assert status == "hazir"
        if scan_at is not None:
            archive.record_scan(scan_at, origin=origin)


def test_kap_alarm_ipucu_ve_ekleme_davranisi(tmp_path, monkeypatch):
    db_path = tmp_path / "kap_arsiv.sqlite"
    simdi = datetime(2026, 12, 6, 12, 0, tzinfo=timezone.utc)
    kart = "✅ THYAO 4s · Üçgen\nKırılım teyitli\n📌 yatırım tavsiyesi değildir"

    # KAP kapalıyken veya arşiv yokken sıfır değişiklik, dosya oluşturulmaz.
    monkeypatch.setattr(config, "KAP_BAGLAM_AKTIF", False)
    assert kap_ipucu_ekle(kart, "THYAO", simdi, arsiv_yolu=db_path) == kart
    assert not db_path.exists()

    monkeypatch.setattr(config, "KAP_BAGLAM_AKTIF", True)
    assert kap_ipucu_ekle(kart, "THYAO", simdi, arsiv_yolu=db_path) == kart
    assert not db_path.exists()

    # 3 saat önce doğrulanmış KAP eklendiğinde tek satırlık ipucu yasal notun üstüne girer.
    _kayit_ekle(
        db_path,
        index=910001,
        ticker="THYAO",
        pub_utc=simdi - timedelta(hours=3),
        quote="Yeni uluslararası uçak bakım sözleşmesi imzalanmıştır.",
        scan_at=simdi - timedelta(minutes=1),
    )
    guncel = kap_ipucu_ekle(kart, "THYAO.IS", simdi, arsiv_yolu=db_path)
    satirlar = guncel.splitlines()
    assert len(satirlar) == 4
    assert satirlar[2].startswith("📰 KAP (3s önce · şirket açıklaması):")
    assert "/kap THYAO" in satirlar[2]
    assert satirlar[3] == "📌 yatırım tavsiyesi değildir"

    # İdempotent: ikinci kez eklendiğinde çoğaltmaz.
    assert kap_ipucu_ekle(guncel, "THYAO", simdi, arsiv_yolu=db_path) == guncel

    # AI kartı zaten KAP'tan söz ediyorsa tekrar etmez; etmiyorsa ekler.
    ai_kapli = "THYAO kırılımı son KAP sözleşmesiyle destekleniyor.\n📌 yatırım tavsiyesi değildir"
    assert kap_ipucu_ekle(
        ai_kapli, "THYAO", simdi, arsiv_yolu=db_path, skip_if_ai_mentions_kap=True
    ) == ai_kapli
    ai_kapsiz = "THYAO hacimli kırılım verdi.\n📌 yatırım tavsiyesi değildir"
    assert "📰 KAP (" in kap_ipucu_ekle(
        ai_kapsiz, "THYAO", simdi, arsiv_yolu=db_path, skip_if_ai_mentions_kap=True
    )

    # Endeks sembolünde sessiz kalır.
    assert kap_alarm_ipucu("XU100", simdi, arsiv_yolu=db_path) == ""

    # Nedensellik: tetik saatinden sonraki bildirim asla görünmez.
    erken = simdi - timedelta(hours=4)
    assert kap_alarm_ipucu("THYAO", erken, arsiv_yolu=db_path) == ""

    # 48 saatten eski bildirim alarm ipucunda sessiz, `/kap THYAO` (7g) sorgusunda görünür.
    bes_gun_sonra = simdi + timedelta(days=5)
    assert kap_alarm_ipucu("THYAO", bes_gun_sonra, arsiv_yolu=db_path, max_age_gun=2) == ""
    yanit_7g = kap_komut_yaniti("THYAO", now=bes_gun_sonra, arsiv_yolu=db_path, hisse_gun=7)
    assert "📰 THYAO · KAP Özeti" in yanit_7g
    assert "bakım sözleşmesi" in yanit_7g


def test_kap_komut_yaniti_tek_hisse_ve_toplu_liste(tmp_path, monkeypatch):
    db_path = tmp_path / "kap_arsiv.sqlite"
    simdi = datetime(2026, 12, 6, 12, 0, tzinfo=timezone.utc)

    monkeypatch.setattr(config, "KAP_BAGLAM_AKTIF", False)
    assert "kapalı" in kap_komut_yaniti("", now=simdi, arsiv_yolu=db_path).lower()

    monkeypatch.setattr(config, "KAP_BAGLAM_AKTIF", True)
    eksik_yanit = kap_komut_yaniti("THYAO", now=simdi, arsiv_yolu=db_path)
    assert "henüz oluşmadı" in eksik_yanit
    assert "bildirimi yok" not in eksik_yanit  # haber yokluğu uydurulmaz

    # Tarama kaydı olmadan GARAN sorgusu da "yok" uydurmaz.
    _kayit_ekle(
        db_path,
        index=920001,
        ticker="THYAO",
        pub_utc=simdi - timedelta(hours=6),
        quote="Filo genişleme anlaşması tamamlandı.",
        topic="sirket_aciklamasi",
        scan_at=None,
    )
    taramasiz = kap_komut_yaniti("GARAN", now=simdi, arsiv_yolu=db_path)
    assert "ilk taramasını tamamlamadı" in taramasiz

    # Tarama damgası + daha yeni ASELS kaydı ekle.
    _kayit_ekle(
        db_path,
        index=920002,
        ticker="ASELS",
        pub_utc=simdi - timedelta(hours=1),
        quote="Savunma sistemleri ihracat sözleşmesi imzalandı.",
        topic="sirket_aciklamasi",
        scan_at=simdi - timedelta(minutes=1),
    )

    detay = kap_komut_yaniti("asels.is", now=simdi, arsiv_yolu=db_path)
    assert "📰 ASELS · KAP Özeti" in detay
    assert "şirket açıklaması" in detay
    assert "TSİ" in detay
    assert "ihracat sözleşmesi" in detay
    assert "Sıklık:" in detay
    assert "yatırım tavsiyesi değildir" in detay

    bos_hisse = kap_komut_yaniti("GARAN", now=simdi, arsiv_yolu=db_path)
    assert "doğrulanmış KAP bildirimi yok" in bos_hisse
    assert "Son arşiv taraması:" in bos_hisse

    # Tarama gerçekten eskiyse (> 10dk) "yok" demek yerine geride olduğunu söyler.
    bayat_hisse = kap_komut_yaniti("GARAN", now=simdi + timedelta(hours=2), arsiv_yolu=db_path)
    assert "taraması geride" in bayat_hisse
    assert "bildirimi yok" not in bayat_hisse

    assert "BIST hissesi değil" in kap_komut_yaniti("XU100", now=simdi, arsiv_yolu=db_path)

    # Sembolsüz `/kap`: en yeni önce (ASELS, sonra THYAO), maks_liste çalışır.
    liste = kap_komut_yaniti(
        "", evren=["THYAO", "ASELS", "GARAN", "XU100"], now=simdi, arsiv_yolu=db_path
    )
    assert "(2 hisse)" in liste
    assert liste.index("ASELS") < liste.index("THYAO")
    assert "GARAN" not in liste

    kisitli = kap_komut_yaniti(
        "", evren=["THYAO", "ASELS"], now=simdi, arsiv_yolu=db_path, maks_liste=1
    )
    assert "1 hisse daha" in kisitli


def test_kap_komutu_sadece_dm_izolasyonu(monkeypatch):
    assert "kap" in telegram_commands.DM_ONLY_KOMUTLARI
    assert "kap" in bot_commands.TELEGRAM_KOMUTLARI
    assert bot_commands.TELEGRAM_KOMUTLARI["kap"] in bot_commands._DM_ONLY_KOMUT_ISLEYICILERI

    dm_menu_adlar = {k for k, _ in acilis_metinleri.DM_KOMUT_MENUSU}
    pub_menu_adlar = {k for k, _ in acilis_metinleri.PUBLIC_ADMIN_KOMUT_MENUSU}
    vars_menu_adlar = {k for k, _ in acilis_metinleri.VARSAYILAN_KOMUT_MENUSU}
    assert "kap" in dm_menu_adlar
    assert "kap" not in pub_menu_adlar
    assert "kap" not in vars_menu_adlar

    assert "kap" in {c for _, c in telegram_menu.MENU_BUTONLARI_DM}
    assert "kap" not in {c for _, c in telegram_menu.MENU_BUTONLARI_PUBLIC}

    # PUBLIC_COMMAND_EXTRA ile bile public'e sızamaz.
    monkeypatch.setattr(bot_commands._pkg, "PUBLIC_COMMAND_EXTRA", ["kap"], raising=False)
    assert "kap" not in bot_commands._public_komut_adlari()


def test_sektor_yogunluk_satiri_panel_ve_sakin_ozetler():
    # Tek hisse birden fazla TF'de varsa 1 sayılır; geçersizler hariç tutulur -> boş.
    tekil = [
        {"stock": "GARAN", "timeframe": "1h", "state": "KIRILIM_TEYITLI"},
        {"stock": "GARAN", "timeframe": "4h", "state": "RETEST_BASARILI"},
        {"stock": "AKBNK", "timeframe": "4h", "state": "KIRILIM_GECERSIZLESTI"},
        {"stock": "ISCTR", "timeframe": "1d", "state": "BASARISIZ_KIRILIM"},
        {"stock": "YKBNK", "timeframe": "1d", "state": "SIKISMA_GUCLENIYOR"},
        {"stock": "THYAO", "timeframe": "4h", "state": "KIRILIM_TEYITLI"},
    ]
    assert sektor_yogunluk_satiri(tekil) == ""

    # 3 banka + 2 havacılık aktif kırılım/retest -> yoğunluk satırı çıkar.
    yogun = [
        {"stock": "GARAN", "timeframe": "4h", "pattern_name": "Üçgen", "state": "KIRILIM_TEYITLI", "quality": 8.2},
        {"stock": "AKBNK", "timeframe": "1h", "pattern_name": "Bayrak", "state": "RETEST_BASARILI", "quality": 7.9},
        {"stock": "ISCTR", "timeframe": "1d", "pattern_name": "Flama", "state": "KIRILIM_OLUSTU", "quality": 7.5},
        {"stock": "THYAO", "timeframe": "4h", "pattern_name": "Üçgen", "state": "KIRILIM_TEYITLI", "quality": 8.4},
        {"stock": "PGSUS", "timeframe": "4h", "pattern_name": "Üçgen", "state": "RETEST_BEKLENIYOR", "quality": 7.2},
        {"stock": "ASELS", "timeframe": "4h", "pattern_name": "Üçgen", "state": "SIKISMA_GUCLENIYOR", "quality": 7.0},
    ]
    assert sektor_yogunluk_satiri(yogun) == "🏭 Sektör yoğunluğu: Bankacılık 3 · Havacılık 2"

    # Panel & sakin özetlerde yer alır ve SATIR_TAVANI korunur.
    panel_txt = panel_raporu("", {}, yogun, ["GARAN", "AKBNK", "ISCTR", "THYAO", "PGSUS", "ASELS"])
    assert "🏭 Sektör yoğunluğu: Bankacılık 3 · Havacılık 2" in panel_txt

    panel_sessiz = panel_raporu("", {}, tekil, ["GARAN", "AKBNK", "THYAO"])
    assert "🏭 Sektör yoğunluğu" not in panel_sessiz

    simdi = datetime(2026, 12, 6, 18, 45, tzinfo=timezone(timedelta(hours=3)))
    gunluk = gunluk_ozet_sakin(
        gun_ozeti={"tam_tarama_guncel": True, "kirilim_teyitli_olay_sayisi": 2, "retest_basarili_olay_sayisi": 1},
        aktif_formasyonlar=yogun,
        simdi=simdi,
    )
    assert "🏭 Sektör yoğunluğu: Bankacılık 3 · Havacılık 2" in gunluk
    assert len(gunluk.splitlines()) <= SATIR_TAVANI

    gun_sonu = gun_sonu_sakin({}, yogun, ["GARAN", "AKBNK", "ISCTR", "THYAO", "PGSUS"], simdi=simdi)
    assert "🏭 Sektör yoğunluğu: Bankacılık 3 · Havacılık 2" in gun_sonu
    assert len(gun_sonu.splitlines()) <= SATIR_TAVANI


def test_public_alarm_kartina_kap_sizmaz(tmp_path, monkeypatch):
    """Stabil/domain dispatch KAP ipucunu YALNIZ DM metnine ekler; public düz kart gider."""
    from types import SimpleNamespace

    from bot import domain_alarm_service, stabil_service

    db_path = tmp_path / "kap_arsiv.sqlite"
    # İpucu olay zamanına (aday bar kapanışı 06.12 13:00 TRT) göre değerlendirilir;
    # tohum da o kapanıştan 2 saat önceye sabitlenir (duvar saati değişkenliği yok).
    bar_kapanis_utc = datetime(2026, 12, 6, 13, 0, tzinfo=timezone(timedelta(hours=3))).astimezone(timezone.utc)
    _kayit_ekle(
        db_path,
        index=930001,
        ticker="THYAO",
        pub_utc=bar_kapanis_utc - timedelta(hours=2),
        quote="Yeni uluslararası uçuş anlaşması imzalanmıştır.",
        scan_at=bar_kapanis_utc - timedelta(minutes=1),
    )
    monkeypatch.setattr(config, "KAP_BAGLAM_AKTIF", True)
    monkeypatch.setattr(config, "KAP_ARSIV_YOLU", str(db_path))
    monkeypatch.setattr(domain_alarm_service.config, "YENI_DOMAIN_ALARM", True)

    yakalanan_stabil = {}

    def _sahte_stabil_teslim(notifier, text, *, dm_text=None, public_text=None, **_kw):
        yakalanan_stabil["dm"] = dm_text
        yakalanan_stabil["pub"] = public_text
        return {"recorded": True, "public": False, "public_managed": True, "dm": True, "any": True}

    monkeypatch.setattr(stabil_service, "_deliver_stabil_message_result", _sahte_stabil_teslim)
    beh = SimpleNamespace(
        reclaim_kind="intrabar_sweep_reclaim", rank_score=9.5, support_level=305.0,
        close_price=310.0, dist_atr=0.4, touch_count=2, unchanged_days=12,
        reclaim_bars_ago=0, momentum_kind=None, vol_ratio=1.4,
    )
    st_cand = stabil_service.StabilAlarmCandidate(
        symbol="THYAO",
        bar_open_ts="2026-12-06T09:00:00+03:00",
        bar_close_ts="2026-12-06T13:00:00+03:00",
        bar_label="06.12 13:00",
        close_price=310.0,
        support_level=305.0,
        behavior=beh,
        card_lines=("Stabil destek üstünde",),
    )
    stabil_service.dispatch_stabil_scan_candidates(
        [st_cand], object(), state_path=str(tmp_path / "stabil_state.json"),
    )
    assert "📰 KAP (" in yakalanan_stabil["dm"]
    assert "📰 KAP" not in yakalanan_stabil["pub"]
    assert yakalanan_stabil["pub"] == stabil_service.format_stabil_reclaim_alert_card(st_cand)

    yakalanan_domain = {}

    def _sahte_domain_teslim(notifier, text, *, dm_text=None, public_text=None, **_kw):
        yakalanan_domain["dm"] = dm_text
        yakalanan_domain["pub"] = public_text
        return {"recorded": True, "public": False, "public_managed": True, "dm": True, "any": True}

    monkeypatch.setattr(domain_alarm_service, "_deliver_message", _sahte_domain_teslim)
    monkeypatch.setattr(domain_alarm_service, "_deliver_charts", lambda *_a, **_kw: None)
    aday = domain_alarm_service.DomainAlarmCandidate(
        symbol="THYAO",
        timeframe="4h",
        bar_open="2026-12-06T09:00:00+03:00",
        bar_close="2026-12-06T13:00:00+03:00",
        bar_label="06.12 13:00",
        bar_index=10,
        close_price=310.0,
        support_level=305.0,
        dist_atr=0.4,
        relation="destek_ustu",
        reasons=(),
        volume_rvol=1.4,
        volume_tier="normal",
        volume_source="bar",
        data_quality="ok",
        card_lines=(),
        rank_score=8.1,
    )
    domain_alarm_service.dispatch_domain_alarm_candidates(
        [aday], object(), state_path=str(tmp_path / "domain_state.json"),
    )
    assert "📰 KAP (" in yakalanan_domain["dm"]
    assert "📰 KAP" not in yakalanan_domain["pub"]
    assert yakalanan_domain["pub"] == domain_alarm_service.format_domain_alarm_card(aday)
