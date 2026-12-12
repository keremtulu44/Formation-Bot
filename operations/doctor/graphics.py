"""Cache tabanlı grafik dumanı; gönderim izni CLI context sözleşmesini korur."""
from __future__ import annotations

from .context import GraphicsContext

import os
from pathlib import Path


def _direnc_dumanini_raporla(context: GraphicsContext, meta: dict, token: str = "", chat_id: str = "") -> None:
    """PNG varlığını direnç katmanının hazır/çizilmiş olmasıyla karıştırma."""
    cizgiler = meta.get("cizgiler")
    katman = cizgiler.get("stabil_direnc") if isinstance(cizgiler, dict) else None
    if not isinstance(katman, dict):
        context.satir(context.WARN, "Stabil direnç durumu raporlanmadı",
              "PNG üretilmesi katmanın hazır veya çizilmiş olduğunu kanıtlamaz.")
    elif katman.get("hazir") is not True:
        durum = context._kisa(katman.get("durum") or "bilinmiyor", 100, token, chat_id)
        neden = context._kisa(katman.get("neden") or "belirtilmemiş", 100, token, chat_id)
        context.satir(context.WARN, "Stabil direnç bu karede hazır değil",
              f"durum: {durum} · neden: {neden}; kaynak/kadraj ve sade görünümü kontrol edin.")
    elif katman.get("cizildi") is not True:
        context.satir(context.WARN, "Stabil direnç hazır ama bu karede çizilmedi",
              "Seviye kadraj dışında veya gösterim kısıtlı olabilir; başka örneği de kontrol edin.")
    else:
        context.satir(context.OK, "Stabil direnç bu karede çizildi",
              "Bu tek örnek diğer semboller, canlı teslim veya veri tazeliğini kanıtlamaz.")


def kontrol_grafik(context: GraphicsContext, token: str, chat_id: str, mesaj_gonder: bool, *,
                   hisse: str = "AKBNK", tf: str = "4h",
                   public_hedef: str = "") -> None:
    """Grafik katmanının canlı dumanı (G4): kare üret, isteğe bağlı gönder.

    Neden `deploy_check` içinde: alarm kareleri `TELEGRAM_GRAFIK=alarm` ile açılıyor
    ve tek hata kaynağı (matplotlib yok / önbellek boş / 413 boyut / yanlış chat)
    log'da kayboluyor. Bu kontrol hepsini tek bakışta ayırıyor. Çizim **yalnız
    önbellekten** veri okur — canlı çekme yapmaz (§4), bu yüzden ilk tarama
    öncesi „veri yok" normaldir (UYARI, hata değil).
    """
    context.bolum("2c) GRAFİK KARESİ DUMANI")
    try:
        import grafik  # noqa: F401
        import matplotlib  # noqa: F401
        context.satir(context.OK, f"Grafik katmanı import edildi (matplotlib {matplotlib.__version__})")
    except Exception as exc:  # noqa: BLE001
        context.satir(context.FAIL, "Grafik katmanı yüklenemedi",
              f"{type(exc).__name__}: {context._kisa(exc, 160, token, chat_id)} · "
              "`bash scripts/install_deploy_dependencies.sh` (matplotlib 3.11.x) sonra yeniden başlat.")
        return
    if not mesaj_gonder and not context.otomatik_grafik_acik(os.environ.get("TELEGRAM_GRAFIK")):
        context.satir(context.OK, "Otomatik alarm grafikleri kapalı", "/grafik komutu yine çalışır. "
              "Fotoğraf göndermeyi denemek için: --grafik-test --send-test-message")
    # Her doktor koşusu kendine ait dizin kullanır; sabit /tmp/grafik_*.png
    # başka kullanıcı/koşuyla çakışabilir ve eski bir kareye güvenilemez.
    import tempfile

    try:
        gecici = tempfile.TemporaryDirectory(prefix="formation-doctor-")
    except OSError as exc:
        context.satir(context.FAIL, "Grafik geçici dizini kullanılamadı", context._kisa(exc, 160, token, chat_id))
        return
    with gecici as dizin:
        context._kontrol_grafik_uretim(token, chat_id, mesaj_gonder, hisse, tf, public_hedef, dizin)


def _kontrol_grafik_uretim(context: GraphicsContext, token: str, chat_id: str, mesaj_gonder: bool,
                           hisse: str, tf: str, public_hedef: str, dizin: str) -> None:
    """Doktor karesini izole dizine üret; çağıran dizini gönderimden sonra siler."""
    try:
        import grafik_uret

        sonuc = grafik_uret.kare_uret(hisse, tf, zone=True, cikti=str(Path(dizin) / "kare.png"))
    except SystemExit as exc:               # `_cerceve_yukle` uyumluluğu
        context.satir(context.WARN, "Kare çizilmedi", f"{context._kisa(exc, 160, token, chat_id)} · "
              "ilk tarama öncesi önbellek boş olabilir (normal).")
        return
    except Exception as exc:  # noqa: BLE001
        context.satir(context.FAIL, "Kare üretimi çöktü", f"{type(exc).__name__}: {context._kisa(exc, 160, token, chat_id)}")
        return
    if not sonuc.get("yol"):
        context.satir(context.WARN, "Kare çizilmedi",
              " · ".join((sonuc.get("meta") or {}).get("uyarilar") or [])
              or sonuc.get("hata") or "neden bilinmiyor")
        return
    meta = sonuc.get("meta") or {}
    kb = float(meta.get("png_kb") or 0)
    context.satir(context.OK, f"Kare üretildi: {hisse} {tf} · {meta.get('mum_sayisi')} mum · {kb} KB · "
              f"{meta.get('sure_ms')} ms · kaynak: {sonuc.get('kaynak')}",
          "Boyut tavanı 500 KB (§6.3); eksik katman varsa kartta da yoktur.")
    eksik = list(meta.get("eksik_katmanlar") or [])
    if eksik:
        context.satir(context.WARN, "Karede eksik katman var", " · ".join(str(x) for x in eksik))
    context._direnc_dumanini_raporla(meta, token, chat_id)
    if kb > 500:
        context.satir(context.FAIL, "Kare Telegram boyut riskinde", f"{kb} KB > 500 KB — kadrajı küçült "
              "(GRAFIK_MUM_MAKS) veya bölge/şerit katmanlarını kapat.")
    if not mesaj_gonder:
        context.satir(context.OK, "Fotoğraf gönderilmedi", "Denemek için: --grafik-test --send-test-message")
        return
    teslim_hedefi = chat_id or public_hedef
    if not (token and teslim_hedefi):
        context.satir(context.FAIL, "token/teslim hedefi yok", "sendPhoto denenemedi.")
        return
    from transport.telegram import foto_gonder

    ok, aciklama = foto_gonder(sonuc["yol"], chat_id=teslim_hedefi, token=token,
                               caption=f"{hisse} · {tf} · kurulum dumanı")
    if ok:
        context.satir(context.OK, "sendPhoto kabul edildi", "Telegram medya akışı çalışıyor (caption + foto).")
    else:
        context.satir(context.FAIL, "sendPhoto reddedildi", context._kisa(aciklama, 160, token, chat_id))
