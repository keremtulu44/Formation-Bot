"""Batch 8 / C2 (8.4) — Kalıcılık: son tarama + 18:45 digest tamponu.

`main.py`'deki kaydet/yükle fonksiyonları canlı durumu global olarak okuyordu;
burada durum (LiveState / DeferredAlertBuffer) ve store PARAMETRE olarak alınır.
main.py'deki `son_tarama_kaydet`, `son_tarama_yukle`, `digest_tamponu_kaydet`,
`digest_tamponu_yukle` artık bu fonksiyonlara delege eden ince adaptörlerdir.

Davranış aynı: Supabase + dosya bağımsız denenir, hiçbir I/O hatası botu
durdurmaz; iki kopyadan en yeni kayıt zamanlı olan seçilir.
"""

import json
import logging
import os
import tempfile
import threading
from datetime import datetime

from config import ISTANBUL_TZ, shutdown_requested
from state.paths import (
    DIGEST_PENDING_SUPABASE_KEY,
    GONDERIM_DURUMU_DOSYA,
    KARNE_DEFTERI_SUPABASE_KEY,
    NOTLAR_SUPABASE_KEY,
    SON_TARAMA_SUPABASE_KEY,
    digest_pending_yolu,
    gonderim_durumu_yolu,
    kayit_zamani,
    son_tarama_data_dir,
    son_tarama_yolu,
    yeni_snapshot,
)

logger = logging.getLogger(__name__)


def son_tarama_kaydet(live_state, store=None, data_dir=None) -> bool:
    """Son listeyi iki yere bağımsız kaydeder; hiçbir I/O hatası botu durdurmaz."""
    try:
        veri = live_state.snapshot()
        formasyon_sayisi = len(veri["formations"])
    except Exception as exc:
        logger.warning("Son tarama kopyası alınamadı: %s", exc)
        return False

    dosya_var, supabase_var = False, False
    gecici_yol = None
    try:
        yol = son_tarama_yolu(data_dir)
        os.makedirs(son_tarama_data_dir(data_dir), exist_ok=True)
        gecici_yol = yol + ".tmp"
        with open(gecici_yol, "w", encoding="utf-8") as dosya:
            json.dump(veri, dosya, ensure_ascii=False, indent=2, default=str)
        os.replace(gecici_yol, yol)
        dosya_var = True
    except Exception as exc:
        logger.warning("Son tarama dosyaya kaydedilemedi: %s", exc)
    finally:
        if gecici_yol is not None:
            try:
                os.remove(gecici_yol)
            except FileNotFoundError:
                pass  # Başarılı os.replace geçici dosyayı zaten kaldırır.
            except Exception as exc:
                logger.warning("Son tarama geçici dosyası temizlenemedi: %s", exc)

    if store is not None and not shutdown_requested() and getattr(store, "writable", True):
        try:
            supabase_var = bool(store.upsert(SON_TARAMA_SUPABASE_KEY, veri))
        except Exception as exc:
            logger.warning("Son tarama Supabase'e kaydedilemedi: %s", exc)
    logger.info(
        "Son tarama kaydedildi: %d formasyon (supabase=%s, dosya=%s)",
        formasyon_sayisi, "var" if supabase_var else "yok", "var" if dosya_var else "yok",
    )
    return dosya_var or supabase_var


def son_tarama_yukle(live_state, store=None, data_dir=None) -> int:
    """Supabase/yerel dosyanın en yenisini yükler; ilk kurulumda sessizce 0 döner."""
    uzak_veri, yerel_veri = None, None
    if store is not None and not shutdown_requested():
        try:
            satirlar = store.get_many([SON_TARAMA_SUPABASE_KEY])
            if isinstance(satirlar, dict):
                uzak_veri = satirlar.get(SON_TARAMA_SUPABASE_KEY)
        except Exception as exc:
            logger.warning("Son tarama Supabase'den okunamadı: %s", exc)
    try:
        with open(son_tarama_yolu(data_dir), encoding="utf-8") as dosya:
            yerel_veri = json.load(dosya)
    except (FileNotFoundError, ValueError, UnicodeError):
        pass  # İlk kurulum/bozuk JSON: diğer kopya varsa onu kullan.
    except Exception as exc:
        logger.warning("Son tarama dosyadan okunamadı: %s", exc)

    try:
        veri = yeni_snapshot(uzak_veri, yerel_veri)
        if veri is None:
            return 0
        sayi = live_state.hydrate(veri)
        if sayi or not veri["formations"]:
            kaynak = "Supabase" if veri is uzak_veri else "yerel dosya"
            logger.info(
                "Kayıtlı son tarama yüklendi (%s): %d formasyon, tarama zamanı %s",
                kaynak, sayi, live_state.status().get("son_tarama_bitis") or "—",
            )
        return sayi
    except Exception as exc:
        logger.warning("Son tarama kaydı yüklenemedi: %s", exc)
        return 0


def digest_tamponu_kaydet(tampon, store=None, data_dir=None, son_digest_gun=None) -> bool:
    """Bekleyen gün içi aday tamponunu Supabase + diske yazar (Batch 5 / B3).

    Neden: tampon yalnız bellekteydi; 18:45'ten önce restart olursa gün içi
    adaylar sessizce kayboluyordu. Yazma sıklığı ana döngüde seyreltilir
    (kaydet_gerekirse), böylece tarama başına yüzlerce yazma oluşmaz.
    """
    veri = tampon.snapshot()
    veri["son_digest_gun"] = son_digest_gun
    veri["kayit_zamani"] = datetime.now(ISTANBUL_TZ).isoformat()
    dosya_var, uzak_var = False, False
    try:
        yol = digest_pending_yolu(data_dir)
        os.makedirs(os.path.dirname(yol), exist_ok=True)
        gecici = yol + ".tmp"
        with open(gecici, "w", encoding="utf-8") as dosya:
            json.dump(veri, dosya, ensure_ascii=False, indent=2, default=str)
        os.replace(gecici, yol)
        dosya_var = True
    except Exception as exc:
        logger.warning("Digest tamponu dosyaya kaydedilemedi: %s", exc)
    if store is not None and not shutdown_requested() and getattr(store, "writable", True):
        try:
            uzak_var = bool(store.upsert(DIGEST_PENDING_SUPABASE_KEY, veri))
        except Exception as exc:
            logger.warning("Digest tamponu Supabase'e kaydedilemedi: %s", exc)
    return dosya_var or uzak_var


def digest_tamponu_yukle(tampon, store=None, data_dir=None):
    """Gönderim durumunu yerel veya yazılabilir uzak kopyadan yükle.

    Salt okunur bir uzak snapshot tüketildiğinde güncellenemez: yeniden
    başlatmalarda aynı eski özeti tekrar göndermek (hatta yerel güncel durumu
    ezmek) mümkündür. Bu nedenle o kopya otomatik gönderim kaynağı değildir;
    yerel kopya varsa kullanılır. Uzak kayıt silinmez, operatör inceleyebilir.
    Yazılabilir store ile eski en-yeni-snapshot davranışı korunur.

    Döner: (yüklenen aday sayısı, kayıttaki `son_digest_gun` ya da None).
    """
    uzak_veri, yerel_veri = None, None
    if store is not None and not shutdown_requested():
        try:
            satirlar = store.get_many([DIGEST_PENDING_SUPABASE_KEY])
            if isinstance(satirlar, dict):
                uzak_veri = satirlar.get(DIGEST_PENDING_SUPABASE_KEY)
            if not getattr(store, "writable", True) and isinstance(uzak_veri, dict):
                bekleyen = uzak_veri.get("bekleyen")
                if isinstance(bekleyen, list) and bekleyen:
                    logger.warning(
                        "Salt okunur uzak digest otomatik yüklenmedi (gün=%s, aday=%d): "
                        "teslim durumu güncellenemediği için tekrar riski var; uzak kayıt korunuyor",
                        uzak_veri.get("gun") or "bilinmiyor", len(bekleyen),
                    )
                uzak_veri = None
        except Exception as exc:
            logger.warning("Digest tamponu Supabase'den okunamadı: %s", exc)
    try:
        with open(digest_pending_yolu(data_dir), encoding="utf-8") as dosya:
            yerel_veri = json.load(dosya)
    except (FileNotFoundError, ValueError, UnicodeError):
        pass
    except Exception as exc:
        logger.warning("Digest tamponu dosyadan okunamadı: %s", exc)

    adaylar = [v for v in (uzak_veri, yerel_veri) if isinstance(v, dict)]
    veri = max(adaylar, key=lambda v: kayit_zamani(v) or datetime.min.replace(tzinfo=ISTANBUL_TZ),
               default=None)
    if veri is None:
        return 0, None
    sayi = tampon.yukle(veri)
    son_digest_gun = None
    if veri.get("son_digest_gun"):
        son_digest_gun = str(veri["son_digest_gun"]).strip() or None
    logger.info(
        "Digest tamponu yüklendi: %d bekleyen aday (gün=%s, son digest=%s)",
        sayi, tampon.gun(), son_digest_gun,
    )
    return sayi, son_digest_gun


# --- HAFTALIK KARNE DEFTERİ (yerel dosya + opsiyonel uzak yedek) -------------
# Kural: Supabase KURULU DEĞİLSE davranış değişmez; yerel dosya tek başına yeter.
# Supabase varsa yalnız yedek/taşıma amaçlı kullanılır (Render /tmp silinmesine karşı).

def karne_defteri_yukle(defter, store=None) -> int:
    """Uzak yedek varsa yerel defterle birleştirir. Eklenen kayıt sayısını döner."""
    if store is None or shutdown_requested():
        return 0
    try:
        satirlar = store.get_many([KARNE_DEFTERI_SUPABASE_KEY])
        uzak = satirlar.get(KARNE_DEFTERI_SUPABASE_KEY) if isinstance(satirlar, dict) else None
    except Exception as exc:  # noqa: BLE001 - yedek okunamazsa karne yerelle çalışır
        logger.debug("Karne defteri uzak yedeği okunamadı: %s", exc)
        return 0
    if not isinstance(uzak, dict):
        return 0
    try:
        eklenen = defter.birlestir(uzak)
        if eklenen:
            logger.info("Karne defteri uzak yedekten birleştirildi: +%d kayıt", eklenen)
        return eklenen
    except Exception as exc:  # noqa: BLE001
        logger.warning("Karne defteri birleştirilemedi: %s", exc)
        return 0


def karne_defteri_kaydet(defter, store=None) -> bool:
    """Defteri uzak yedeğe yazar (yerel dosya `KarneDefteri.kaydet` ile zaten yazıldı)."""
    if shutdown_requested():
        # Yerel atomik kayıt kapanışta da korunur; yalnız uzak yedek atlanır.
        defter.kaydet()
        return False
    if store is None or not getattr(store, "writable", True):
        return False
    try:
        return bool(store.upsert(KARNE_DEFTERI_SUPABASE_KEY, defter.snapshot()))
    except Exception as exc:  # noqa: BLE001
        logger.debug("Karne defteri uzak yedeğe yazılamadı: %s", exc)
        return False


# --- Beklenti notları (2026-12-03) -------------------------------------------
# Notlar yerel dosyada tutulur; Supabase `bot_store` aynası deploy'da silinmeyi
# önler. Ayna okunamazsa/yazılamazsa notlar yerelle çalışmaya devam eder.

def not_defteri_yukle(defter, store=None) -> int:
    """Uzak ayna varsa yerel defterle birleştirir. Eklenen kayıt sayısını döner."""
    if store is None or shutdown_requested():
        return 0
    try:
        satirlar = store.get_many([NOTLAR_SUPABASE_KEY])
        uzak = satirlar.get(NOTLAR_SUPABASE_KEY) if isinstance(satirlar, dict) else None
    except Exception as exc:  # noqa: BLE001 - ayna okunamazsa notlar yerelle çalışır
        logger.debug("Not defteri uzak aynası okunamadı: %s", exc)
        return 0
    if not isinstance(uzak, dict):
        return 0
    try:
        eklenen = defter.birlestir(uzak)
        if eklenen:
            logger.info("Not defteri uzak aynadan birleştirildi: +%d kayıt", eklenen)
        return eklenen
    except Exception as exc:  # noqa: BLE001
        logger.warning("Not defteri birleştirilemedi: %s", exc)
        return 0


def not_defteri_kaydet(defter, store=None) -> bool:
    """Not defterini uzak aynaya yazar."""
    if shutdown_requested():
        defter.kaydet()
        return False
    if store is None or not getattr(store, "writable", True):
        return False
    try:
        return bool(store.upsert(NOTLAR_SUPABASE_KEY, defter.snapshot()))
    except Exception as exc:  # noqa: BLE001
        logger.debug("Not defteri uzak aynaya yazılamadı: %s", exc)
        return False


def gonderim_durumu_yukle(data_dir=None) -> dict:
    """Gönderim gün işaretlerini okur; dosya yok/bozuksa {} döner (bot durmaz)."""
    try:
        with open(gonderim_durumu_yolu(data_dir), encoding="utf-8") as dosya:
            veri = json.load(dosya)
        return veri if isinstance(veri, dict) else {}
    except FileNotFoundError:
        return {}
    except Exception as exc:  # noqa: BLE001 - I/O hatası botu durdurmaz
        logger.warning("Gönderim durumu okunamadı (%s): %s", GONDERIM_DURUMU_DOSYA, exc)
        return {}


# Both update paths modify the SAME file; read-modify-write must be serialized.
_GUNLUK_KILIT = threading.RLock()


def _gonderim_durumu_atom_yaz(yol, veri):
    klasor = os.path.dirname(yol) or "."
    os.makedirs(klasor, exist_ok=True)
    fd, gecici = tempfile.mkstemp(prefix=f".{os.path.basename(yol)}.", suffix=".tmp", dir=klasor)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as cikti:
            json.dump(veri, cikti, ensure_ascii=False, indent=2, default=str)
        os.replace(gecici, yol)
    finally:
        try:
            os.remove(gecici)
        except FileNotFoundError:
            pass


def gonderim_durumu_kaydet(guncelleme: dict, data_dir=None) -> bool:
    """İşaretleri mevcut dosyayla birleştirip atomik yazar."""
    with _GUNLUK_KILIT:
        try:
            mevcut = gonderim_durumu_yukle(data_dir)
            mevcut.update(guncelleme or {})
            _gonderim_durumu_atom_yaz(gonderim_durumu_yolu(data_dir), mevcut)
            return True
        except Exception as exc:  # noqa: BLE001 - I/O hatası botu durdurmaz
            logger.warning("Gönderim durumu yazılamadı (%s): %s", GONDERIM_DURUMU_DOSYA, exc)
            return False


# === GÜNLÜK DURUM (restart gün sürekliliği) ===============================
# NEDEN VAR (canlı denetim, 02.10.2026): Render'da gün ortasında restart/deploy
# olunca şunlar kayboluyordu:
#   1) günlük sayaçlar -> 18:45 kanal özeti "❌ 8 başarısız / 8 tarama" diyordu,
#      gerçek gün ise "❌ 9 / 10 tarama" (deneyle ölçüldü).
#   2) özet işaretleri -> restart 09:55'ten sonra olursa sabah notu İKİ KEZ
#      gidiyordu (deneyle doğrulandı).
#   3) public bütçe sayaçları -> günlük/saatlik tavan sıfırlanıp spam koruması
#      zayıflıyordu.
#   4) public olay kuyruğu -> tur ortasında restart'ta bültendeki olaylar
#      sessizce kayboluyordu.
# Hepsi tek dosyada, GÜN damgalı tutulur; gün değişince otomatik sıfırlanır.
def _bugun_iso(gun=None) -> str:
    if gun is None:
        return datetime.now(ISTANBUL_TZ).date().isoformat()
    if isinstance(gun, datetime):
        return gun.date().isoformat()
    return str(gun)


def gunluk_durum_yukle(gun=None, data_dir=None) -> dict:
    """Bugüne ait kalıcı gün durumu; kayıt başka güne aitse/bozuksa {} döner.

    Dönen sözlük: {"gun": ISO, "sayaclar": {...}, "ozet_gunleri": {...}, "public": {...}}
    """
    bugun = _bugun_iso(gun)
    try:
        veri = gonderim_durumu_yukle(data_dir).get("gunluk") or {}
        if not isinstance(veri, dict) or veri.get("gun") != bugun:
            return {}
        return veri
    except Exception as exc:  # noqa: BLE001 - I/O hatası botu durdurmaz
        logger.debug("Günlük durum okunamadı: %s", exc)
        return {}


def gunluk_durum_guncelle(patch: dict, gun=None, data_dir=None) -> bool:
    """Günlük durumun verilen alt sözlüklerini günceller (atomik + kilitli).

    Gün değiştiyse kayıt SIFIRDAN kurulur (dünün sayaçları bugüne taşınmaz).
    `patch` içindeki anahtarlar üst düzeyde birleştirilir; iç sözlükler çağıranın
    sahipliğindedir (örn. notifier "public" alt ağacını kendisi yönetir).
    """
    bugun = _bugun_iso(gun)
    with _GUNLUK_KILIT:
        try:
            dosya = gonderim_durumu_yukle(data_dir)
            mevcut = dosya.get("gunluk") or {}
            if not isinstance(mevcut, dict) or mevcut.get("gun") != bugun:
                mevcut = {"gun": bugun}
            mevcut.update(patch or {})
            dosya["gunluk"] = mevcut
            _gonderim_durumu_atom_yaz(gonderim_durumu_yolu(data_dir), dosya)
            return True
        except Exception as exc:  # noqa: BLE001 - I/O hatası botu durdurmaz
            logger.warning("Günlük durum yazılamadı: %s", exc)
            return False
