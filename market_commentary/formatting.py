"""Telegram-safe formatting for private daily and weekly market reports."""
from __future__ import annotations

import re
from datetime import datetime
from typing import Any, Mapping

from config import ISTANBUL_TZ

TELEGRAM_REPORT_LIMIT = 3_850
_CITATION_RE = re.compile(r"\[(N\d+|D\d{4}-\d{2}-\d{2}-N\d+)\]")
_TOPIC_LABELS = {
    "macro_rates_fx": "makro · dolar/faiz",
    "geopolitics_energy": "jeopolitik · savaş/enerji",
    "supply_demand": "arz-talep",
    "macro_geopolitics_energy": "makro · jeopolitik/enerji",
    "industrial_demand": "sanayi talebi",
    "macro_energy_flows": "makro · enerji/sermaye akışı",
    "market": "piyasa",
    "company_disclosures": "şirket bildirimi",
}


def _tr_number(value: Any, decimals: int = 2) -> str:
    try:
        number = float(value)
        if not (number == number and abs(number) != float("inf")):
            return "—"
        rendered = f"{number:,.{decimals}f}"
        return rendered.replace(",", "_").replace(".", ",").replace("_", ".")
    except (TypeError, ValueError, OverflowError):
        return "—"


def _local_time(value: Any) -> str:
    if not value:
        return "zaman bilinmiyor"
    try:
        stamp = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
        if stamp.tzinfo is None:
            return stamp.strftime("%d.%m %H:%M") + " (saat dilimi bilinmiyor)"
        return stamp.astimezone(ISTANBUL_TZ).strftime("%d.%m %H:%M TSİ")
    except (TypeError, ValueError, OverflowError):
        return str(value)[:40]


def _cited_sources(text: str, sources: list[Mapping[str, Any]]) -> list[Mapping[str, Any]]:
    cited = set(_CITATION_RE.findall(text or ""))
    return [source for source in sources if str(source.get("source_id") or "") in cited]


def _source_line(source: Mapping[str, Any]) -> str:
    source_id = str(source.get("source_id") or "N?")
    title = str(source.get("title") or "Başlık yok").replace("\n", " ").strip()[:90]
    domain = str(source.get("domain") or "kaynak bilinmiyor")[:45]
    published = _local_time(source.get("published_at")) if source.get("published_at") else "yayın saati belirtilmedi"
    kind = " · KAP alanı" if source.get("kind") == "kap" else ""
    candidate = " · kaynak/içerik doğrulanmadı" if source.get("content_verified") is not True else ""
    topic = _TOPIC_LABELS.get(str(source.get("topic") or ""), "")
    topic_text = f" · {topic}" if topic else ""
    freshness = (
        " · yayın zamanı doğrulanamadı"
        if source.get("content_verified") is not True or source.get("publication_time_verified") is not True
        else ""
    )
    url = str(source.get("url") or "").strip()
    return f"[{source_id}] {title} — {domain}{kind}{topic_text}{candidate}; {published}{freshness}\n{url}"


def _daily_data_lines(report: Mapping[str, Any]) -> list[str]:
    snapshots = report.get("snapshots") if isinstance(report.get("snapshots"), Mapping) else {}
    lines: list[str] = []
    for symbol, label in (("XAUUSD", "Altın"), ("XAGUSD", "Gümüş"), ("XU100", "BIST 100")):
        item = snapshots.get(symbol) if isinstance(snapshots, Mapping) else None
        if not isinstance(item, Mapping) or item.get("status") != "available":
            lines.append(f"• {label} ({symbol}): tamamlanmış veri yok.")
            continue
        daily = item.get("last_completed_daily") if isinstance(item.get("last_completed_daily"), Mapping) else None
        hourly = item.get("last_completed_hourly") if isinstance(item.get("last_completed_hourly"), Mapping) else None
        sources = item.get("sources") if isinstance(item.get("sources"), Mapping) else {}
        d_source = sources.get("daily") if isinstance(sources.get("daily"), Mapping) else {}
        h_source = sources.get("hourly") if isinstance(sources.get("hourly"), Mapping) else {}
        pieces = [f"• {label} ({symbol})"]
        unit = str(item.get("unit") or "")
        if daily:
            pieces.append(
                f"1g kapanış {_tr_number(daily.get('close'))} {unit} ({daily.get('session_label') or _local_time(daily.get('timestamp'))})"
            )
        if hourly:
            pieces.append(
                f"son tamamlanmış 1s {_tr_number(hourly.get('close'))} @ {_local_time(hourly.get('completed_at'))}"
            )
        d_ticker = str(d_source.get("provider_symbol") or "bilinmiyor")
        h_ticker = str(h_source.get("provider_symbol") or "bilinmiyor")
        pieces.append(f"seri 1g/1s: {d_ticker}/{h_ticker}")
        lines.append(" · ".join(pieces))
    return lines


def _append_cited_sources(lines: list[str], commentary: str, sources: list[Mapping[str, Any]], heading: str) -> None:
    cited = _cited_sources(commentary, sources)
    if cited:
        lines.extend(["", heading])
        lines.extend(_source_line(source) for source in cited)


def _fit_message(prefix: list[str], commentary: str, suffix: list[str]) -> str:
    """Metni sınıra sığdırırken kaynak URL'si ve sabit veri notlarını koru."""
    message = "\n".join([*prefix, commentary, *suffix])
    if len(message) <= TELEGRAM_REPORT_LIMIT:
        return message
    fixed = "\n".join([*prefix, "", *suffix])
    budget = max(0, TELEGRAM_REPORT_LIMIT - len(fixed))
    trimmed = commentary[:budget].rstrip()
    if len(trimmed) < len(commentary):
        trimmed = trimmed.rsplit("\n", 1)[0].rstrip() or trimmed
    message = "\n".join([*prefix, trimmed, *suffix])
    if len(message) <= TELEGRAM_REPORT_LIMIT:
        return message
    # Bu nokta yalnızca aşırı uzun/çok sayıda kaynak URL'sinde görülür. Bozuk
    # URL kesmek yerine güvenli, atıfsız bir kısa metin döndür.
    compact = "\n".join([prefix[0], prefix[1], "", trimmed, "", suffix[-1]])
    return compact[:TELEGRAM_REPORT_LIMIT]


def format_daily_report_message(report: Mapping[str, Any]) -> str:
    """AI yorumunu, kapanmış fiyat kesitini ve atıf yapılan kaynakları DM'e hazırla."""
    day = str(report.get("date") or "tarih bilinmiyor")
    as_of = _local_time(report.get("as_of"))
    commentary = str(report.get("commentary") or "").strip()
    news = report.get("news") if isinstance(report.get("news"), Mapping) else {}
    sources = news.get("results") if isinstance(news.get("results"), list) else []
    sources = [item for item in sources if isinstance(item, Mapping)]
    meta = f"Veri kesiti: {as_of} · web isteği: {_local_time(news.get('retrieved_at'))}"
    if sources:
        if news.get("provider") == "apiwrapper_web":
            meta += "\n⚠️ Web adayları AI çıktısıdır; arama, URL, içerik ve tarih bağımsız doğrulanmadı."
        else:
            meta += "\n⚠️ Web kaynakları, içerikleri ve tarihleri bağımsız doğrulanmadı."
    prefix = [
        f"🌙 AKŞAM PİYASA YORUMU · {day}",
        meta,
        "",
        *_daily_data_lines(report),
        "",
    ]
    suffix: list[str] = []
    status = str(news.get("status") or "unknown")
    note = {
        "not_configured": "📰 ApiWrapper web yapılandırılmamış; haber doğrulaması yapılmadı.",
        "error": "📰 ApiWrapper web isteği başarısız; haber yokluğu çıkarılamaz.",
        "empty": "📰 Web kaynağı adayı yok; haber yokluğu doğrulanamadı.",
        "unverified_empty": "📰 Web modeli aday döndürmedi; aramanın gerçekleştiği doğrulanamadı.",
        "partial": "📰 Web istekleri kısmi yanıt verdi; aramanın gerçekleştiği doğrulanmadı.",
    }.get(status)
    if note:
        suffix.extend(["", note])
    cited = _cited_sources(commentary, sources)
    if cited:
        suffix.extend(["", "🔎 AI metninde atıf yapılan kaynaklar:"])
        suffix.extend(_source_line(source) for source in cited)
    suffix.extend([
        "",
        "XAU/XAG 24 saatlik piyasalardır; 20:00 TSİ günlük kapanış değildir. Yatırım tavsiyesi değildir.",
    ])
    return _fit_message(prefix, commentary, suffix)


def format_weekly_report_message(report: Mapping[str, Any]) -> str:
    week_id = str(report.get("week_id") or "hafta bilinmiyor")
    commentary = str(report.get("commentary") or "").strip()
    sources = report.get("source_refs") if isinstance(report.get("source_refs"), list) else []
    sources = [item for item in sources if isinstance(item, Mapping)]
    report_dates = report.get("daily_report_dates")
    if isinstance(report_dates, list) and report_dates:
        period = f"{report_dates[0]} – {report_dates[-1]}"
    else:
        period = f"{report.get('week_start') or '—'} – {report.get('week_end') or '—'}"
    meta = f"Kapsam: {period} · {len(report.get('daily_report_ids') or [])} günlük rapor"
    if sources:
        meta += "\n⚠️ Arşivdeki web kaynakları, içerikleri ve tarihleri bağımsız doğrulanmadı."
    prefix = [
        f"🗓 HAFTALIK PİYASA SENTEZİ · {week_id}",
        meta,
        "",
    ]
    suffix: list[str] = []
    cited = _cited_sources(commentary, sources)
    if cited:
        suffix.extend(["", "🔎 Atıf yapılan haftalık kaynaklar:"])
        suffix.extend(_source_line(source) for source in cited)
    suffix.extend(["", "Yalnız arşivlenmiş günlük raporlar ve kaynaklar kullanıldı. Yatırım tavsiyesi değildir."])
    return _fit_message(prefix, commentary, suffix)
