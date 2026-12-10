"""Alarm metni v3: veriden hesaplanan karar iskeleti (karar + kanıt + eşikler).

Neden bu modül var
------------------
Eski akış modelden tek bir serbest paragraf istiyordu ("🧭 Genel Tablo /
📍 Kritik Denge ve Seviyeler"). Model, hangi rakamın neden önemli olduğunu
bilmediği için aynı TF'leri ve RVOL değerlerini tekrar ediyor, "klasik beklenti
↑ ile çelişiyor" gibi cümlelerle sonucu gizliyordu. Bu modül, kartın *iskeletini*
veriden üretir:

  * Kırılım yönü, seviye, TF (tetikleyici).
  * Anormal hacimler (RVOL ≥ 1,5 ya da ≤ 0,5) ve normal olduğu bilgisi.
  * MTF uyum/çelişki: tetik TF'sine göre hangi TF'ler aynı, hangileri ters.
  * Fiyatın en yakın bölgelere göre konumu (destek/direnç).
  * **Eşikler**: bozulma ve devam sınırı, yalnız verideki seviyelerden.
  * KAP durumu: kayıt var / kayıt yok / doğrulanamadı (üç ayrı durum).

Model bu iskeleti *yeniden yorumlamaz*; yalnız kısa, net cümlelere döker.
Eşik seviyeleri modelin uydurabileceği bir alan değildir: burada üretilir,
doğrulamada (commentary.validate_ai_commentary) bu listeye karşı denetlenir.

Bu modül ağsızdır, motor state'ine yazmaz, alarm göndermez. Saf fonksiyonlardan
oluşur; `build_api_prompt` içinden çağrılır.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from decimal import Decimal, InvalidOperation
import math
from typing import Any, Mapping, Sequence

TF_ORDER = ("1h", "2h", "4h", "1d")
TF_SHORT = {"1h": "1s", "2h": "2s", "4h": "4s", "1d": "1g"}

#: Sadece bu eşiklerin dışındaki RVOL "anormal" sayılır ve karta yazılır.
RVOL_ANORMAL_UST = 1.5
RVOL_ANORMAL_ALT = 0.5

#: Tetik TF'sine göre anlamlı MTF kümesi (1s tetikte 2s/4s/1g tümü bağlamdır).
_MTF_SCOPE = {
    "1h": ("2h", "4h", "1d"),
    "2h": ("1h", "4h", "1d"),
    "4h": ("1h", "2h", "1d"),
    "1d": ("4h", "2h", "1h"),
}

STATE_TR = {
    "KIRILIM_TEYITLI": "Kırılım teyitli",
    "KIRILIM_ADAY": "Kırılım adayı (teyitsiz)",
    "KIRILIM_ADAYI": "Kırılım adayı (teyitsiz)",
    "RETEST_BASARILI": "Retest başarılı",
    "RETEST_BEKLENIYOR": "Retest bekleniyor",
    "RETEST_EDILIYOR": "Retest ediliyor",
    "KIRILIM_GECERSIZLESTI": "Kırılım geçersizleşti",
    "STABIL_GERI_ALIM": "Stabil geri alım",
    "YENI_DOMAIN": "Teknik tetikleme",
}
#: Tetikleyici yoksa formasyon durumundan okunur (manuel `/ai` bağlamı).
PATTERN_STATE_TR = {
    "SIKISMA_GUCLENIYOR": "sıkışma güçleniyor",
    "OLGUNLASIYOR": "olgunlaşıyor",
    "KIRILIM_TEYITLI": "kırılım teyitli",
    "KIRILIM_ADAY": "kırılım adayı",
}
#: KAP durumu modele düz Türkçe gider; ham enum sızdırmayız.
KAP_STATE_TR = {"var": "kayıt var", "yok": "kayıt yok", "dogrulanamadi": "doğrulanamadı"}


@dataclass(frozen=True, slots=True)
class Seviye:
    """Kartta yazılabilecek tek bir fiyat seviyesi (kaynaklı)."""

    price: float
    role: str          # "break", "zone", "stabil", "structure", "support_level"
    label: str         # "kırılan üst bant", "+OB 324,75–331,75", "Stabil destek"
    tf: str | None = None

    def as_dict(self) -> dict[str, Any]:
        return {"price": self.price, "role": self.role, "label": self.label, "tf": self.tf}


@dataclass(frozen=True, slots=True)
class Esik:
    """Karar eşiği: yön, seviye, anlam, kaynak."""

    direction: str     # "up" | "down"
    price: float
    kind: str          # "bozulma" | "devam" | "onay"
    note: str          # "kırılım geçersiz, banda dönüş"
    source: str        # "kırılan seviye", "+OB 306,00–313,00" ...

    def as_dict(self) -> dict[str, Any]:
        return {"direction": self.direction, "price": self.price, "kind": self.kind,
                "note": self.note, "source": self.source}


@dataclass
class KararVerisi:
    """Modelin yorumlayacağı, VERİDEN üretilmiş karar iskeleti."""

    symbol: str
    main_tf: str
    state: str
    state_tr: str
    pattern: str | None
    direction: str | None                     # "yukarı" | "aşağı" | None
    level: float | None                       # kırılan seviye
    close: float | None
    summary: str
    structure_same: list[str] = field(default_factory=list)
    structure_opposite: list[str] = field(default_factory=list)
    structure_unknown: list[str] = field(default_factory=list)
    volume_anormal: list[tuple[str, float, str]] = field(default_factory=list)  # (tf, rvol, yorum)
    volume_normal: list[str] = field(default_factory=list)
    zone_lines: list[str] = field(default_factory=list)
    kap_state: str = "yok"                    # "var" | "yok" | "dogrulanamadi"
    kap_note: str = ""
    thresholds: list[Esik] = field(default_factory=list)
    allowed_levels: list[Seviye] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    data_quality: str | None = None
    threshold_reason: str | None = None
    invalid_reason: str | None = None
    counter_evidence: list[str] = field(default_factory=list)

    def as_dict(self) -> dict[str, Any]:
        return {
            "symbol": self.symbol,
            "main_tf": self.main_tf,
            "state": self.state,
            "state_tr": self.state_tr,
            "pattern": self.pattern,
            "direction": self.direction,
            "level": self.level,
            "close": self.close,
            "summary": self.summary,
            "structure_same": [TF_SHORT.get(tf, tf) for tf in self.structure_same],
            "structure_opposite": [TF_SHORT.get(tf, tf) for tf in self.structure_opposite],
            "structure_unknown": [TF_SHORT.get(tf, tf) for tf in self.structure_unknown],
            "volume_anormal": [
                {"tf": TF_SHORT.get(tf, tf), "rvol": round(rvol, 2), "yorum": yorum}
                for tf, rvol, yorum in self.volume_anormal
            ],
            "volume_normal": [TF_SHORT.get(tf, tf) for tf in self.volume_normal],
            "zone_lines": list(self.zone_lines),
            "kap_state": self.kap_state,
            "kap_note": self.kap_note,
            "thresholds": [esik.as_dict() for esik in self.thresholds],
            "allowed_levels": [seviye.as_dict() for seviye in self.allowed_levels],
            "invalid_reason": self.invalid_reason,
            "counter_evidence": list(self.counter_evidence),
            "warnings": list(self.warnings),
            "data_quality": self.data_quality,
        }


# --- küçük yardımcılar -------------------------------------------------------

def _num(value: Any) -> float | None:
    if value is None or isinstance(value, bool):
        return None
    try:
        number = float(value)
    except (TypeError, ValueError, OverflowError):
        return None
    return number if math.isfinite(number) else None


def _tf(value: Any) -> str | None:
    token = str(value or "").strip().lower()
    return token if token in TF_ORDER else None


def tf_kisa(tf: str | None) -> str:
    return TF_SHORT.get(str(tf or "").lower(), str(tf or ""))


def _dir_up(value: Any) -> bool | None:
    """Yönü tek noktada normalize et: 'yukarı'/'up'/+1 -> True."""
    if value is None or isinstance(value, bool):
        return None
    if isinstance(value, (int, float)):
        return True if value > 0 else (False if value < 0 else None)
    token = str(value).strip().lower()
    if token in {"yukarı", "yukari", "up", "↑", "+1", "1", "bullish"}:
        return True
    if token in {"aşağı", "asagi", "down", "↓", "-1", "bearish"}:
        return False
    return None


def _zone_side(zone: Mapping[str, Any]) -> bool | None:
    """Bölgenin destek mi direnç mi olduğunu yön/konumdan çıkar."""
    direction = str(zone.get("direction") or "").strip().lower()
    if direction in {"pozitif", "+", "bullish"}:
        return True      # pozitif bölge: alıcı bölgesi, altında destek
    if direction in {"negatif", "-", "bearish"}:
        return False     # negatif bölge: satıcı bölgesi, üstünde direnç
    return None


def _fmt_price(value: float) -> str:
    """Fiyat metni: tam sayıysa 2 hane, değilse işlem adımına (0,01) yuvarla."""
    try:
        number = float(value)
    except (TypeError, ValueError):
        return ""
    if not math.isfinite(number) or number <= 0:
        return ""
    rounded = round(number + 1e-9, 2)
    text = f"{rounded:.2f}"
    return text.replace(".", ",")


def _dec_text(value: float) -> str:
    """Sayıyı ondalıklı metne çevir (kayan nokta artığı temizlenir)."""
    try:
        return str(Decimal(repr(float(value))).normalize())
    except (InvalidOperation, ValueError):
        return ""


def _escape(text: Any) -> str:
    """`<`, `>`, `&` kaçışlar; etiket kaçırma (prompt injection) engellenir."""
    return (str(text or "")
            .replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;"))


def _dedupe(seq: Sequence[Any]) -> list[Any]:
    seen: set[Any] = set()
    out: list[Any] = []
    for item in seq:
        if item in seen:
            continue
        seen.add(item)
        out.append(item)
    return out


# --- bölge/ seviye toplama ---------------------------------------------------

def _zones_near(row: Mapping[str, Any], close: float | None, *, limit: int = 3) -> list[dict[str, Any]]:
    """Fiyata en yakın, aynı yönlü bölgeleri birleştirip döndürür."""
    zones = [z for z in (row.get("zones") or []) if isinstance(z, Mapping)]
    if not zones:
        return []
    merged: list[dict[str, Any]] = []
    for zone in zones:
        low, high = _num(zone.get("lower")), _num(zone.get("upper"))
        if low is None or high is None or low > high:
            continue
        candidate = {
            "family": str(zone.get("family") or "?"),
            "direction": str(zone.get("direction") or ""),
            "lower": low,
            "upper": high,
            "state": zone.get("state"),
            "terminal": bool(zone.get("terminal")),
            "touches": zone.get("episodes") if isinstance(zone.get("episodes"), int) else None,
        }
        if candidate["terminal"]:
            continue
        merged.append(candidate)

    # Aynı aile + aynı yön + kesişen bantlar tek aralık yazılır.
    changed = True
    while changed:
        changed = False
        for i in range(len(merged)):
            for j in range(i + 1, len(merged)):
                a, b = merged[i], merged[j]
                if (a["family"] == b["family"] and a["direction"] == b["direction"]
                        and a["lower"] <= b["upper"] + 1e-9 and b["lower"] <= a["upper"] + 1e-9):
                    a["lower"] = min(a["lower"], b["lower"])
                    a["upper"] = max(a["upper"], b["upper"])
                    if a.get("touches") is not None and b.get("touches") is not None:
                        a["touches"] = max(a["touches"], b["touches"])
                    merged.pop(j)
                    changed = True
                    break
            if changed:
                break

    def distance(zone: Mapping[str, Any]) -> float:
        if close is None:
            return float("inf")
        low, high = float(zone["lower"]), float(zone["upper"])
        if low <= close <= high:
            return 0.0
        return min(abs(close - low), abs(close - high))

    merged.sort(key=distance)
    return merged[:limit]


def _zone_label(zone: Mapping[str, Any]) -> str:
    sign = "+" if str(zone.get("direction")) in {"pozitif", "+"} else "−"
    return f"{sign}{zone.get('family', '?')} {_fmt_price(zone['lower'])}–{_fmt_price(zone['upper'])}"


# --- yapı uyumu --------------------------------------------------------------

def _structure_state(row: Mapping[str, Any]) -> str | None:
    ms = row.get("market_structure") or {}
    if ms.get("status") != "available":
        return None
    external = (ms.get("scopes") or {}).get("dış")
    if not isinstance(external, Mapping):
        return None
    state = str(external.get("state") or "").strip()
    return state or None


def _direction_of_structure(state: str | None) -> bool | None:
    if not state:
        return None
    if state in {"yukarı yönlü", "yukarı geçişte"}:
        return True
    if state in {"aşağı yönlü", "aşağı geçişte"}:
        return False
    return None


def _pattern_for(row: Mapping[str, Any], tf: str) -> dict[str, Any]:
    pattern = row.get("pattern") or {}
    if pattern.get("status") != "available":
        return {}
    return {"type": pattern.get("type"), "state": pattern.get("state"),
            "break": _dir_up(pattern.get("break_direction")),
            "classic": _dir_up(pattern.get("classic_direction"))}


# --- ana üretici -------------------------------------------------------------

def build_karar_verisi(
    packet: Mapping[str, Any],
    trigger: Mapping[str, Any] | None = None,
    *,
    kap_context: Mapping[str, Any] | None = None,
    kap_state: str | None = None,
) -> KararVerisi:
    """Veri paketinden karar iskeletini üretir. Ağ yok; yalnız verilen veri."""
    symbol = str(packet.get("symbol") or "").strip().upper()
    main_tf = _tf(packet.get("main_tf")) or "4h"
    timeframes = packet.get("timeframes") or {}
    row_main = timeframes.get(main_tf) or {}
    pattern = str((trigger or {}).get("pattern_name") or
                  (row_main.get("pattern") or {}).get("type") or "").strip() or None
    state = str((trigger or {}).get("state") or "").strip().upper()
    direction = _dir_up((trigger or {}).get("direction"))
    if direction is None:
        direction = _dir_up((trigger or {}).get("break_dir"))
    level = _num((trigger or {}).get("level"))
    if level is None:
        level = _num((trigger or {}).get("break_price"))
    close = _num((trigger or {}).get("close")) or _num(row_main.get("last_close"))
    pattern_info = _pattern_for(row_main, main_tf)
    if direction is None:
        direction = pattern_info.get("break")
    if level is None:
        # Formasyonun gerçekleşmiş kırılım seviyesi veride varsa kullan.
        level = _num((trigger or {}).get("break_price"))
    summary = str((trigger or {}).get("summary") or "").strip()
    # Geçersizleşme nedeni ve karşı kanıt, kararın kendisidir: kartta kalmalı.
    invalid_reason = str((trigger or {}).get("invalid_reason") or "").strip()
    counter = (trigger or {}).get("counter_evidence") or ()
    if isinstance(counter, str):
        counter = (counter,)
    counter_items = [str(item).strip() for item in counter if str(item).strip()]

    if not state and pattern_info.get("state"):
        state = str(pattern_info["state"]).strip().upper()
    if state in STATE_TR:
        state_tr = STATE_TR[state]
    elif state in PATTERN_STATE_TR:
        state_tr = PATTERN_STATE_TR[state]
    elif state:
        state_tr = state.replace("_", " ").lower()
    else:
        state_tr = "yön teyitli değil"
    veri = KararVerisi(
        symbol=symbol,
        main_tf=main_tf,
        state=state,
        state_tr=state_tr,
        pattern=pattern,
        direction="yukarı" if direction is True else ("aşağı" if direction is False else None),
        level=level,
        close=close,
        summary=summary,
        invalid_reason=invalid_reason or None,
        counter_evidence=counter_items,
    )

    # --- yapı uyumu ---
    unknown: list[str] = []
    for tf in _MTF_SCOPE.get(main_tf, ()):
        row = timeframes.get(tf) or {}
        if row.get("status") != "available":
            unknown.append(tf)      # o TF'te veri yok: "belirsiz" değil, yok.
            continue
        state_tf = _structure_state(row)
        tf_dir = _direction_of_structure(state_tf)
        if tf_dir is None:
            unknown.append(tf)      # yapı geçişte/hesaplanamadı: yön bilinmiyor
        elif direction is not None and tf_dir == direction:
            veri.structure_same.append(tf)
        elif direction is not None:
            veri.structure_opposite.append(tf)
        else:
            unknown.append(tf)
    # Tetik TF'sinin kendi dış yapısı ayrıca çelişki olarak işaretlenir.
    main_struct = _direction_of_structure(_structure_state(row_main))
    if direction is not None and main_struct is not None and main_struct != direction:
        veri.warnings.append(f"{tf_kisa(main_tf)} dış yapısı kırılım yönünün tersi")
    veri.structure_unknown = unknown

    # --- hacim: yalnız anormal RVOL; asla döküm yok ---
    # Kural: ana TF'nin RVOL'u her zaman; diğer TF'lerden yalnız EN uç tek
    # değer. Dört TF'nin dökümü kartı dolduruyor ve hangi bilginin önemli
    # olduğunu gizliyordu.
    normal: list[str] = []
    others: list[tuple[str, float, str]] = []
    main_rvol = _num(row_main.get("last_bar_rvol"))
    for tf in (main_tf, *_MTF_SCOPE.get(main_tf, ())):
        row = timeframes.get(tf) or {}
        if row.get("status") != "available":
            continue
        rvol = _num(row.get("last_bar_rvol"))
        if rvol is None or rvol <= 0:
            continue
        if rvol >= RVOL_ANORMAL_UST:
            item = (tf, rvol, "hacim artışı")
        elif rvol <= RVOL_ANORMAL_ALT:
            item = (tf, rvol, "hacim kuruması")
        else:
            normal.append(tf)
            continue
        if tf == main_tf:
            veri.volume_anormal.append(item)
        else:
            others.append(item)
    if others:
        en_uc = max(others, key=lambda item: abs(math.log(item[1])))
        veri.volume_anormal.append(en_uc)
    veri.volume_normal = [tf for tf in normal if tf != main_tf] if veri.volume_anormal else normal

    # --- bölgeler: fiyatın konumu ---
    near = _zones_near(row_main, close)
    for zone in near:
        label = _zone_label(zone)
        side = _zone_side(zone)
        position = "bilinmiyor"
        if close is not None:
            if close < zone["lower"] - 1e-9:
                position = "altında"
            elif close > zone["upper"] + 1e-9:
                position = "üstünde"
            else:
                position = "içinde"
        role = ""
        if side is True:
            role = "destek" if position in {"üstünde", "içinde"} else "aşağıda destek"
        elif side is False:
            role = "direnç" if position in {"altında", "içinde"} else "yukarıda direnç"
        touches = f", {zone['touches']} temas" if zone.get("touches") else ""
        tail = f" — {role}" if role else ""
        veri.zone_lines.append(f"{label} fiyat {position}{touches}{tail}")
        veri.allowed_levels.append(Seviye(float(zone["lower"]), "zone", label, main_tf))
        veri.allowed_levels.append(Seviye(float(zone["upper"]), "zone", label, main_tf))

    # --- eşikler (yalnız veriden) ---
    structure_levels = [price for price in (
        _num(level_item.get("price")) for level_item in (row_main.get("chart_levels") or [])
        if isinstance(level_item, Mapping)) if price is not None]
    veri.thresholds, neden = _thresholds(veri, near, close, direction, level, structure_levels)
    veri.threshold_reason = neden
    for price in structure_levels:
        veri.allowed_levels.append(Seviye(price, "structure", "yapı seviyesi", main_tf))
    for esik in veri.thresholds:
        veri.allowed_levels.append(Seviye(esik.price, "threshold", esik.source, main_tf))
    if level is not None:
        veri.allowed_levels.append(Seviye(level, "break", "kırılan seviye", main_tf))
    for key, role in (("chart_stabil_support", "stabil"), ("chart_stabil_resistance", "stabil")):
        value = _num(row_main.get(key))
        if value is not None:
            veri.allowed_levels.append(
                Seviye(value, role, "Stabil destek" if "support" in key else "Stabil direnç", main_tf)
            )

    # --- KAP: üç ayrı durum ---
    veri.kap_state, veri.kap_note = _kap_durumu(kap_context)
    if kap_state:
        # Çağıran KAP köprüsünden durumu zaten biliyorsa (var/yok/doğrulanamadı)
        # karar bloğu bu durumu taşır; `<ek_baglam>` metniyle çelişmez.
        veri.kap_state = kap_state
        if kap_state == "yok" and veri.kap_note == "KAP arşivi okunamadı (bağlam yok)":
            veri.kap_note = "son 7 günde bildirim yok"
    if (trigger or {}).get("data_quality"):
        veri.data_quality = str((trigger or {}).get("data_quality"))
    return veri


def _thresholds(
    veri: KararVerisi,
    near: Sequence[Mapping[str, Any]],
    close: float | None,
    direction: bool | None,
    level: float | None,
    structure_levels: Sequence[float] = (),
) -> tuple[list[Esik], str | None]:
    """Bozulma/devam/teyit eşiklerini yalnız verideki seviyelerden seçer.

    Kurallar (seviye uydurulmaz):
      * Teyit (yalnız kırılım adayında) = kırılan seviyenin kendisi; aday
        kırılım teyitli sayılmaz, kapanışın bu seviyenin ötesine geçmesi gerekir.
      * Bozulma = kırılan seviye; kırılım geri alınırsa geçersizleşir.
      * Devam = fiyatın önündeki ilk bölge kenarı; bölge yoksa kırılan seviyenin
        ötesindeki ilk yapı seviyesi; o da yoksa kırılan seviyenin kendisi
        (kapanış zaten ötesinde olduğu için bu, "seyirin korunması" eşiğidir).
    İkinci dönen değer: eşik üretilemediyse neden (`None` = üretildi).
    """
    out: list[Esik] = []
    if direction is None or close is None:
        return out, "yön veya kapanış yok"
    is_candidate = str(veri.state or "").upper() in {"KIRILIM_ADAY", "KIRILIM_ADAYI"}
    support_zones = [z for z in near if _zone_side(z) is True]
    resist_zones = [z for z in near if _zone_side(z) is False]
    if is_candidate and level is not None:
        # Aday kırılımda tek anlamlı eşik TEYİT'tir: bozulma/devam ikilisi
        # henüz doğmadı; aynı fiyatı iki eşiğe yazmak kafa karıştırır.
        out.append(Esik("up" if direction is True else "down", level, "teyit",
                        "kapanışla teyit gelir", "kırılan seviye"))
        return out, None
    if direction is True:
        if level is not None:
            out.append(Esik("down", level, "bozulma", "kırılım geçersizleşir, banda dönüş",
                            "kırılan seviye"))
        elif support_zones:
            nearest = max(support_zones, key=lambda z: float(z["upper"]))
            out.append(Esik("down", float(nearest["upper"]), "bozulma",
                            "destek altı kırılım geçersizleşir", _zone_label(nearest)))
        above = [z for z in resist_zones if float(z["lower"]) > close + 1e-9]
        if above:
            nearest = min(above, key=lambda z: float(z["lower"]))
            out.append(Esik("up", float(nearest["lower"]), "devam",
                            "sonraki direnç bölgesi", _zone_label(nearest)))
        else:
            higher = sorted(value for value in structure_levels if value > close + 1e-9)
            if higher:
                out.append(Esik("up", float(higher[0]), "devam",
                                "sonraki yapı seviyesi", "yapı seviyesi"))
    else:
        if level is not None:
            out.append(Esik("up", level, "bozulma", "kırılım geçersizleşir, banda dönüş",
                            "kırılan seviye"))
        elif resist_zones:
            nearest = min(resist_zones, key=lambda z: float(z["lower"]))
            out.append(Esik("up", float(nearest["lower"]), "bozulma",
                            "direnç üstü kırılım geçersizleşir", _zone_label(nearest)))
        below = [z for z in support_zones if float(z["upper"]) < close - 1e-9]
        if below:
            nearest = max(below, key=lambda z: float(z["upper"]))
            out.append(Esik("down", float(nearest["upper"]), "devam",
                            "sonraki destek bölgesi", _zone_label(nearest)))
        else:
            lower = sorted((value for value in structure_levels if value < close - 1e-9),
                           reverse=True)
            if lower:
                out.append(Esik("down", float(lower[0]), "devam",
                                "sonraki yapı seviyesi", "yapı seviyesi"))
    if out and not any(esik.kind == "devam" for esik in out):
        veri.warnings.append("devam eşiği: veride fiyatın ötesinde bölge/yapı seviyesi yok")
    return out, None


def _kap_durumu(kap_context: Mapping[str, Any] | None) -> tuple[str, str]:
    """KAP'ı 'var' / 'yok' / 'doğrulanamadı' olarak ayır (belirsizlik gizlenmez)."""
    if not kap_context:
        return "dogrulanamadi", "KAP arşivi okunamadı (bağlam yok)"
    durum = str(kap_context.get("durum") or "").strip().lower()
    if durum == "var":
        baglam = kap_context.get("baglam") or {}
        olay = str(baglam.get("olay") or "").strip()
        if len(olay) > 90:
            olay = olay[:89].rstrip() + "…"
        return "var", olay or "bildirim var"
    if durum == "yok":
        return "yok", "son 7 günde bildirim yok"
    neden = str(kap_context.get("neden") or "") .strip()
    return "dogrulanamadi", f"tarama durumu belirsiz ({neden or 'doğrulanmadı'})"


# --- modele giden kısa sözleşme ---------------------------------------------

def render_karar_bloku(veri: KararVerisi) -> list[str]:
    """`<karar_verisi>` XML bölümü: karar + eşik + izinli seviyeler."""
    lines = ["<karar_verisi>"]
    token = "-" if not veri.direction else ("↑" if veri.direction == "yukarı" else "↓")
    pieces = [f"Tetik: {tf_kisa(veri.main_tf)} {_escape(veri.pattern or 'formasyon')} · "
              f"{_escape(veri.state_tr or veri.state or 'durum bilinmiyor')}"]
    if veri.direction:
        pieces.append(f"yön {token}")
    if veri.level is not None:
        pieces.append(f"seviye {_fmt_price(veri.level)}")
    lines.append(" · ".join(pieces) + ".")
    if veri.close is not None:
        lines.append(f"Kapanış: {_fmt_price(veri.close)}.")
    if veri.summary:
        # Tetikleyici özeti dışarıdan gelebilir: XML sınırını kıramaz.
        lines.append("Tetik özeti: " + _escape(veri.summary))
    if veri.invalid_reason:
        lines.append("Geçersizleşme nedeni: " + _escape(veri.invalid_reason))
    if veri.counter_evidence:
        lines.append("Karşı kanıt: " + _escape("; ".join(veri.counter_evidence)))
    if veri.structure_same or veri.structure_opposite or veri.structure_unknown:
        parts = []
        if veri.structure_same:
            parts.append("uyumlu " + ", ".join(tf_kisa(tf) for tf in veri.structure_same))
        if veri.structure_opposite:
            parts.append("çelişkili " + ", ".join(tf_kisa(tf) for tf in veri.structure_opposite))
        if veri.structure_unknown:
            parts.append("kontrol edilemedi " + ", ".join(tf_kisa(tf) for tf in veri.structure_unknown))
        lines.append("Yapı: " + "; ".join(parts) + ".")
    if veri.volume_anormal:
        lines.append("Anormal hacim: " + "; ".join(
            f"{tf_kisa(tf)} {('%.2f' % rvol).replace('.', ',')}× ({yorum})"
            for tf, rvol, yorum in veri.volume_anormal) + ".")
    else:
        lines.append("Anormal hacim: yok.")
    if veri.volume_normal:
        lines.append("Normal hacim: " + ", ".join(tf_kisa(tf) for tf in veri.volume_normal) + ".")
    if veri.zone_lines:
        lines.append("Bölge: " + "; ".join(veri.zone_lines) + ".")
    kap_tr = KAP_STATE_TR.get(veri.kap_state, veri.kap_state)
    lines.append(f"KAP: {kap_tr} — {veri.kap_note}.")
    if veri.thresholds:
        lines.append("Eşikler (yalnız bu seviyeler yazılır):")
        for esik in veri.thresholds:
            yon = "üzeri" if esik.direction == "up" else "altı"
            lines.append(
                f"- {esik.kind}: {tf_kisa(veri.main_tf)} kapanış {_fmt_price(esik.price)} {yon} — "
                f"{esik.note} ({esik.source})"
            )
    else:
        neden = veri.threshold_reason or "yön teyitli değil"
        lines.append(f"Eşikler: yok ({neden}); fiyat yazma, '📌 Eşikler' altına "
                     f"'• Eşik: {neden}' yaz.")
    # Yalnız eşik ve kırılım seviyeleri izinli olarak listelenir; bölge kenarları
    # (""" +OB 364,00–374,00 """ gibi) modelin serbestçe yazması için değildir.
    izinli = _dedupe([_fmt_price(level.price) for level in veri.allowed_levels
                      if level.role in {"threshold", "break"}])
    if izinli:
        lines.append("İzinli fiyatlar: " + "; ".join(izinli) + ".")
    else:
        lines.append("İzinli fiyatlar: yok; yalnız aşağıdaki eşikleri yaz.")
    if veri.data_quality:
        # Eksik/bayat veri uyarısı modele aynen taşınır: "yeni teyit çıkarma"
        # kuralı bu notla birlikte anlam kazanır.
        lines.append("Veri durumu: " + _escape(veri.data_quality))
    if veri.warnings:
        lines.append("Veri notu: " + "; ".join(veri.warnings) + ".")
    lines.append("</karar_verisi>")
    return lines


def render_alarm_context(
    packet: Mapping[str, Any],
    trigger: Mapping[str, Any] | None = None,
    *,
    kap_state: str | None = None,
) -> tuple[list[str], KararVerisi]:
    """Canlı alarm için az sayıda, olay rolü belirgin facts üret; grafik dökümünü ekleme."""
    decision = build_karar_verisi(packet, trigger, kap_state=kap_state)
    timeframes = packet.get("timeframes") or {}
    rank = {tf: index for index, tf in enumerate(TF_ORDER)}
    main_rank = rank[decision.main_tf]
    lines = ["<alarm_olayi>"]
    direction = decision.direction or "bilinmiyor"
    lines.append(
        f"Tetik: {tf_kisa(decision.main_tf)} {_escape(decision.pattern or 'teknik olay')}; "
        f"durum {_escape(decision.state_tr or 'bilinmiyor')}; yön {direction}."
    )
    if decision.close is not None:
        lines.append(f"Tetik TF kapanışı: {_fmt_price(decision.close)}.")
    if decision.level is not None:
        lines.append(f"Tetik seviyesi: {_fmt_price(decision.level)}.")

    def _state(tf: str) -> str:
        row = timeframes.get(tf) or {}
        if row.get("status") != "available":
            return "veri yok"
        state = _direction_of_structure(_structure_state(row))
        if state is None or decision.direction is None:
            return "yön belirlenemedi"
        return "tetikle uyumlu" if state == (decision.direction == "yukarı") else "tetikle ters"

    shorter = [tf for tf in _MTF_SCOPE.get(decision.main_tf, ()) if rank[tf] < main_rank]
    longer = [tf for tf in _MTF_SCOPE.get(decision.main_tf, ()) if rank[tf] > main_rank]
    if shorter:
        lines.append("Daha kısa TF yapısı: " + "; ".join(
            f"{tf_kisa(tf)} {_state(tf)}" for tf in shorter) + ".")
    if longer:
        lines.append("Daha uzun TF yapısı: " + "; ".join(
            f"{tf_kisa(tf)} {_state(tf)}" for tf in longer) + ".")
    main_row = timeframes.get(decision.main_tf) or {}
    main_pattern = main_row.get("pattern") or {}
    apex_left = main_pattern.get("apex_bars_remaining") if isinstance(main_pattern, Mapping) else None
    apex_progress = main_pattern.get("apex_progress") if isinstance(main_pattern, Mapping) else None
    try:
        apex_left_num = int(apex_left)
        progress_num = float(apex_progress)
        if apex_left_num > 0 and math.isfinite(progress_num) and progress_num >= 0.85:
            lines.append(
                f"Formasyon geometrisi tahmini apexe yakın: ilerleme {progress_num:.0%}, "
                f"tahmini kalan {apex_left_num} ana-TF barı. Bu, kırılım yönü/garantisi değildir."
            )
    except (TypeError, ValueError, OverflowError):
        pass

    # RVOL her zaman kendi zaman diliminin son kapanmış mumunu, kendi 20-bar
    # taban çizgisine göre ölçer. Diğer TF'ler ana tetik hacminin yerine geçmez.
    volume_lines: list[str] = []
    for tf in (decision.main_tf, *_MTF_SCOPE.get(decision.main_tf, ())):
        row = timeframes.get(tf) or {}
        if row.get("status") != "available":
            continue
        rvol = _num(row.get("last_bar_rvol"))
        if rvol is None or rvol <= 0:
            continue
        label = "düşük" if rvol <= RVOL_ANORMAL_ALT else (
            "yüksek" if rvol >= RVOL_ANORMAL_UST else "olağan")
        volume_lines.append(f"{tf_kisa(tf)} son kapanmış mum RVOL {_fmt_price(rvol)}× ({label})")
    if volume_lines:
        lines.append("TF başına hacim (her biri kendi 20-bar tabanına göredir): "
                     + "; ".join(volume_lines) + ".")

    near = _zones_near(main_row, decision.close, limit=1)
    if near and decision.zone_lines:
        lines.append("Tetik TF en yakın bölge: " + decision.zone_lines[0] + ".")
    if decision.counter_evidence:
        lines.append("Olay karşı kanıtı: " + "; ".join(_escape(item) for item in decision.counter_evidence[:2]) + ".")
    if decision.invalid_reason:
        lines.append("Olay geçersizleşme bilgisi: " + _escape(decision.invalid_reason) + ".")
    for threshold in decision.thresholds[:2]:
        side = "üzeri" if threshold.direction == "up" else "altı"
        lines.append(f"Kaynaklı koşul: {threshold.kind}, {tf_kisa(decision.main_tf)} kapanış "
                     f"{_fmt_price(threshold.price)} {side} ({threshold.source}).")
    lines.append(f"KAP durumu: {KAP_STATE_TR.get(decision.kap_state, decision.kap_state)}.")
    if decision.kap_note and decision.kap_state == "dogrulanamadi":
        lines.append("KAP notu: " + _escape(decision.kap_note) + ".")
    if decision.data_quality:
        lines.append("Veri kalitesi: " + _escape(decision.data_quality) + ".")
    lines.append("</alarm_olayi>")
    return lines, decision


def close_tokens(veri: KararVerisi, extra: Sequence[Any] = ()) -> set[str]:
    """Kapanışın kendisi de bir fiyattır: karta yazılmasına izin verilir.

    Yalnız kapanış ve tetikteki kapanış; keyfi fiyat değil.
    """
    values: list[Any] = [veri.close, *extra]
    tokens: set[str] = set()
    for value in values:
        number = _num(value)
        if number is None:
            continue
        tokens.add(f"{round(number, 2):.2f}".replace(".", ","))
        tokens.add(f"{round(number, 2):.2f}")
        tokens.add(_dec_text(round(number, 2)))
    return {token for token in tokens if token}


def allowed_price_tokens(veri: KararVerisi, extra: Sequence[float] = ()) -> set[str]:
    """Kartın yazabileceği fiyat seviyelerinin normalize edilmiş metin kümesi."""
    tokens: set[str] = set()
    for level in veri.allowed_levels:
        # Yalnız 2 haneli (işlem adımı) ve ham değer; tek haneli/tam sayı
        # yuvarlama kabul edilmez (102,50 -> 102,5 yazılırsa seviye değişir).
        candidates = {round(level.price, 2), level.price}
        for candidate in candidates:
            text = _dec_text(candidate)
            if text:
                tokens.add(text)
                try:
                    tokens.add(str(Decimal(text).normalize()))
                except InvalidOperation:
                    pass
        text = _fmt_price(level.price)
        if text:
            tokens.add(text.replace(",", "."))
        normalized = Decimal(_fmt_price(level.price).replace(",", "."))
        if normalized == normalized.to_integral_value():
            tokens.add(str(int(normalized)))
    for value in extra:
        number = _num(value)
        if number is None:
            continue
        text = _dec_text(number)
        if text:
            tokens.add(text)
        tokens.add(_fmt_price(number).replace(",", "."))
    return tokens
