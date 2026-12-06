# -*- coding: utf-8 -*-
"""Sakin (kısa) günlük özet ve gün sonu mesajları.

NEDEN: 18:45 "Günlük Özet" ve 20:00 "Gün Sonu Analizi" mesajları 60–120 satıra
çıkıyordu. Slot ızgarası, cache etiketi, fetch sayıları ve huni gibi teşhis
satırları bildirimin amacını gölgeliyordu. Bu modül aynı veriden YALNIZ karar
için gerekeni yazar; ayrıntı zaten komutlarda duruyor:

    /panel         tam slot ızgarası + TOP 12
    /formasyonlar  tüm adaylar
    /durum         huni, AI, kuyruk, veri tazeliği
    /akis          mum çekme ve alarm eleme sicili

KURALLAR
  * Mesaj başına en fazla ~20 satır; bölüm başına en fazla `madde_siniri` madde.
  * Uyarı yalnız aksiyon gerektiriyorsa yazılır (tarama başarısız, güncel tam
    tarama yok). "Eşik altı", "huni", "fetch" satırları bildirime girmez.
  * Sayı, yön oku ve kritik seviye korunur; tekrar eden etiket ve süslü ayraç yok.
  * Zaman dilimi kısaltması her yerde aynıdır (1s · 2s · 4s · 1g).

Saf fonksiyonlardır: ağ, saat ve global durum okumazlar; `simdi` verilebilir.
"""
from __future__ import annotations

from datetime import datetime

from config import ISTANBUL_TZ
from reporting.format import (
    panel_aday_puani, panel_kritik_anahtar, panel_sembol, panel_sembol_anahtari,
    sayi, tf_kisa, kisa_durum,
)

AY_KISA = ("Oca", "Şub", "Mar", "Nis", "May", "Haz",
           "Tem", "Ağu", "Eyl", "Eki", "Kas", "Ara")
PIYASA_SIRASI = ("XU100", "XAUUSD", "XAGUSD")
# Durum grupları: panel ile aynı mantık (KIRILIM* ve RETEST* önekten sayılır).
DURUM_GRUPLARI = (
    ("KIRILIM", "kırılım"),
    ("RETEST", "retest"),
    ("FORMASYON_TAMAMLANDI", "tamamlanan"),
    ("SIKISMA_GUCLENIYOR", "sıkışma"),
)
SATIR_TAVANI = 26          # beklenen üst sınır; testler bunu denetler


def _ara_satir(satirlar: list) -> None:
    """Bölüm öncesi boş satır; son satır zaten boşsa ekleme (çift boşluk olmasın)."""
    if satirlar and satirlar[-1] != "":
        satirlar.append("")


def _tarih(now: datetime) -> str:
    return f"{now.day:02d} {AY_KISA[now.month - 1]} {now:%H:%M}"


def _sayi(deger, varsayilan: int = 0) -> int:
    try:
        return int(deger or 0)
    except (TypeError, ValueError):
        return varsayilan


def _float(deger, varsayilan: float = 0.0) -> float:
    try:
        return float(deger or 0.0)
    except (TypeError, ValueError):
        return varsayilan


def _yon(break_dir) -> str:
    try:
        bd = int(break_dir)
    except (TypeError, ValueError):
        return ""
    return "↑" if bd == 1 else ("↓" if bd == -1 else "")


def _madde(kayit: dict, ek: str = "") -> str:
    """Tek satırlık olay maddesi: yön · sembol · TF · desen (· ek)."""
    parcalar = [p for p in (
        _yon(kayit.get("break_dir")),
        str(kayit.get("stock_name") or kayit.get("stock") or "?").upper(),
        tf_kisa(kayit.get("timeframe")),
        str(kayit.get("pattern_name") or "").strip(),
    ) if p]
    satir = "• " + " ".join(parcalar)
    return f"{satir} · {ek}" if ek else satir


def _kaliteye_gore(kayitlar: list) -> list:
    """Bölüm içi sıra: kalite puanı yüksek olan önce (eşitlikte gelen sıra)."""
    def _anahtar(k):
        try:
            return -float(k.get("confidence_score") or k.get("quality") or 0)
        except (TypeError, ValueError):
            return 0.0
    return sorted(kayitlar, key=_anahtar)


def _durum_sayilari(kayitlar: list) -> list:
    """`[(etiket, adet), …]` — yalnız sıfırdan büyük gruplar."""
    sayac = {ad: 0 for _, ad in DURUM_GRUPLARI}
    for k in kayitlar:
        s = str(k.get("state") or "").upper()
        for onek, ad in DURUM_GRUPLARI:
            if (s.startswith(onek) if onek in ("KIRILIM", "RETEST") else s == onek):
                sayac[ad] += 1
                break
    return [(ad, sayac[ad]) for _, ad in DURUM_GRUPLARI if sayac[ad]]


def _piyasa_satiri(piyasa) -> str:
    if not isinstance(piyasa, dict) or not piyasa:
        return ""
    parcalar = []
    for sym in PIYASA_SIRASI:
        veri = piyasa.get(sym)
        if not isinstance(veri, dict):
            continue
        fiyat = veri.get("fiyat")
        deg = veri.get("degisim")
        parca = f"{sym} {sayi(fiyat, 2)}" if fiyat is not None else sym
        if deg is not None:
            try:
                d = float(deg)
                ok = "↑" if d > 0 else ("↓" if d < 0 else "→")
                parca += f" {ok}%{abs(d):.2f}".replace(".", ",")
            except (TypeError, ValueError):
                pass
        parcalar.append(parca)
    return ("Piyasa: " + " · ".join(parcalar)) if parcalar else ""


def _hareket_satiri(movers) -> str:
    """Günün hareketi: yalnız en çok yükselen ve en çok düşen (tek satır)."""
    if not isinstance(movers, dict):
        return ""

    def _ilk(anahtar, isaret):
        for a in movers.get(anahtar) or []:
            if not isinstance(a, dict) or not a.get("sembol"):
                continue
            try:
                d = float(a.get("degisim") or 0)
            except (TypeError, ValueError):
                continue
            if d * isaret > 0:
                return f"{a['sembol']} %{abs(d):.2f}".replace(".", ",")
        return ""

    yukselen = _ilk("yukselen", 1)
    dusen = _ilk("dusen", -1)
    parcalar = [p for p in (f"↑ {yukselen}" if yukselen else "",
                            f"↓ {dusen}" if dusen else "") if p]
    return ("Hareket: " + " · ".join(parcalar)) if parcalar else ""


def _son_tarama_satiri(ozet: dict) -> str:
    ham = ozet.get("son_basarili_tam_tarama")
    if not ham:
        return ""
    try:
        an = ham if isinstance(ham, datetime) else datetime.fromisoformat(
            str(ham).replace("Z", "+00:00"))
        if an.tzinfo is None:
            an = ISTANBUL_TZ.localize(an)
        else:
            an = an.astimezone(ISTANBUL_TZ)
    except (TypeError, ValueError, OverflowError):
        return ""
    return f"Son tam tarama: {an:%H:%M} ✓"


def gunluk_ozet_sakin(aktif_formasyonlar, gun_ozeti=None, *, piyasa=None, movers=None,
                      izleme=None, izleme_toplam=None, acil=None, sessiz_iptal=0,
                      sikisma_min=0.0, simdi=None, madde_siniri: int = 3,
                      genislik: str = "") -> str:
    """18:45 DM günlük özeti — karar için gerekenler, en fazla ~20 satır."""
    now = simdi or datetime.now(ISTANBUL_TZ)
    ozet = gun_ozeti if isinstance(gun_ozeti, dict) else {}
    guncel_biliniyor = "tam_tarama_guncel" in ozet
    guncel = bool(ozet.get("tam_tarama_guncel")) if guncel_biliniyor else True
    snapshot = [f for f in (aktif_formasyonlar or []) if isinstance(f, dict)]
    if guncel_biliniyor and not guncel:
        snapshot = []          # eski formasyon yeni sonuç gibi gösterilmez
    sinir = max(1, int(madde_siniri or 1))

    satirlar = [f"📋 Günlük Özet · {_tarih(now)}", ""]

    teyitli_n = _sayi(ozet.get("kirilim_teyitli_olay_sayisi"))
    retest_n = _sayi(ozet.get("retest_basarili_olay_sayisi"))
    gecersiz_n = _sayi(ozet.get("kirilim_gecersizlesti_olay_sayisi"))
    if teyitli_n or retest_n or gecersiz_n:
        satirlar.append("Bugün: " + " · ".join((
            f"{teyitli_n} teyitli", f"{retest_n} retest", f"{gecersiz_n} geçersizleşme")))
    for satir in (_piyasa_satiri(piyasa), _hareket_satiri(movers), str(genislik or "").strip()):
        if satir:
            satirlar.append(satir)

    from reporting.bolgeler import sektor_yogunluk_satiri
    _yogunluk = sektor_yogunluk_satiri(snapshot)

    teyitli = _kaliteye_gore([f for f in snapshot if f.get("state") == "KIRILIM_TEYITLI"])
    retest = _kaliteye_gore([f for f in snapshot if f.get("state") == "RETEST_BASARILI"])
    sikisan = _kaliteye_gore([
        f for f in snapshot
        if f.get("state") == "SIKISMA_GUCLENIYOR"
        and _float(f.get("contraction")) >= _float(sikisma_min)])

    def _bolum(baslik: str, kayitlar: list, ekli: bool = False) -> None:
        if not kayitlar:
            return
        _ara_satir(satirlar)
        satirlar.append(f"{baslik} ({len(kayitlar)})")
        for k in kayitlar[:sinir]:
            ek = ""
            if ekli:
                ek = f"daralma %{_float(k.get('contraction')) * 100:.0f}"
            satirlar.append(_madde(k, ek))
        if len(kayitlar) > sinir:
            satirlar.append(f"… {len(kayitlar) - sinir} tane daha")

    _bolum("✅ Teyitli kırılım", teyitli)
    _bolum("🎯 Retest başarılı", retest)
    _bolum("⚡ Sıkışanlar", sikisan, ekli=True)
    if _yogunluk and len(satirlar) + 1 < SATIR_TAVANI - 4:
        satirlar.append(_yogunluk)
    if not (teyitli or retest or sikisan):
        _ara_satir(satirlar)
        satirlar.append("Şu an öne çıkan teyitli olay ya da sıkışma yok."
                        if guncel or not guncel_biliniyor else
                        "Güncel tam tarama yok; eski formasyonlar gösterilmedi.")

    acil_liste = [a for a in (acil or [])
                  if isinstance(a, dict) and isinstance(a.get("veri"), dict)]
    if acil_liste:
        _ara_satir(satirlar)
        satirlar.append(f"📬 Kapanışta bekleyen teyitli ({len(acil_liste)})")
        for a in acil_liste[:sinir]:
            d = a["veri"]
            parcalar = [str(d.get("stock_name") or "?").upper(), tf_kisa(d.get("timeframe")),
                        str(d.get("pattern_name") or "").strip(), kisa_durum(d.get("state"))]
            satirlar.append("• " + " ".join(p for p in parcalar if p))
        if len(acil_liste) > sinir:
            satirlar.append(f"… {len(acil_liste) - sinir} tane daha")

    kuyruk = []
    izleme_adet = _sayi(izleme_toplam) if izleme_toplam is not None else len(izleme or [])
    if izleme_adet:
        kuyruk.append(f"İzleme listesi: {izleme_adet} aday → /formasyonlar")
    if _sayi(sessiz_iptal):
        kuyruk.append(f"Not: {_sayi(sessiz_iptal)} teyit iptali anlık bildirilmedi")
    if guncel_biliniyor and not guncel:
        kuyruk.append("⚠️ Bugün güncel tam tarama yok")
    else:
        son = _son_tarama_satiri(ozet)
        if son:
            kuyruk.append(son)
    if kuyruk:
        _ara_satir(satirlar)
        satirlar.extend(kuyruk)
    satirlar.append("📌 yatırım tavsiyesi değildir")
    return "\n".join(satirlar)


def gun_sonu_sakin(durum, formations, aktif_hisseler, *, simdi=None, adet: int = 5) -> str:
    """20:00 gün sonu mesajı — sayılar + en iyi adaylar; ızgara `/panel`de."""
    now = simdi or datetime.now(ISTANBUL_TZ)
    st = durum if isinstance(durum, dict) else {}
    kayitlar = [f for f in (formations or []) if isinstance(f, dict)]
    evren = list(aktif_hisseler or [])
    sinir = max(1, int(adet or 1))

    satirlar = [f"🌙 Gün Sonu · {_tarih(now)}", ""]
    hesaplanan = st.get("son_tarama_hissesi")
    beklenen = st.get("son_tarama_beklenen_hisse") or len(evren)
    if hesaplanan is not None:
        satirlar.append(f"Tarama: {hesaplanan}/{beklenen} sembol · {len(kayitlar)} formasyon")
    else:
        satirlar.append(f"Tarama: {len(evren)} sembol · {len(kayitlar)} formasyon")
    sayilar = _durum_sayilari(kayitlar)
    if sayilar:
        satirlar.append(" · ".join(f"{n} {ad}" for ad, n in sayilar))
    from reporting.bolgeler import sektor_yogunluk_satiri
    yogunluk_gs = sektor_yogunluk_satiri(kayitlar)
    if yogunluk_gs:
        satirlar.append(yogunluk_gs)
    if str(st.get("son_tarama_durumu") or "") == "basarisiz":
        satirlar.append("⚠️ Son tarama eksik/başarısız; sayılar eski olabilir")

    if not kayitlar:
        satirlar.append("Bugün formasyon kaydı yok")
    else:
        sirali = sorted(kayitlar, key=panel_kritik_anahtar)[:sinir]
        _ara_satir(satirlar)
        satirlar.append(f"En iyi {len(sirali)} aday")
        for i, k in enumerate(sirali, 1):
            parcalar = [
                f"{str(k.get('stock') or '?').upper()} {tf_kisa(k.get('timeframe'))} "
                f"{str(k.get('pattern_name') or '').strip()}".strip(),
                sayi(panel_aday_puani(k), 1),
                panel_sembol(k.get("state")),
            ]
            kritik = k.get("critical_price")
            if kritik is not None:
                try:
                    if float(kritik) > 0:
                        parcalar.append(sayi(kritik))
                except (TypeError, ValueError):
                    pass
            satirlar.append(f"{i}. " + " · ".join(p for p in parcalar if p and p != "—"))
        anahtar = panel_sembol_anahtari(sirali)
        if anahtar:
            _ara_satir(satirlar)
            satirlar.append(anahtar)

    _ara_satir(satirlar)
    satirlar.append("Tam panel: /panel · Tüm adaylar: /formasyonlar")
    satirlar.append("📌 yatırım tavsiyesi değildir")
    return "\n".join(satirlar)
