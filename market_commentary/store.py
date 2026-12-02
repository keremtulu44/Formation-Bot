"""Daily/weekly market-commentary archive (atomic local files + optional Supabase)."""
from __future__ import annotations

import json
import logging
import os
import tempfile
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Any, Iterable, Mapping

import config

logger = logging.getLogger(__name__)
REMOTE_PREFIX = "state:market_commentary:"


def iso_week_id(day: date) -> str:
    year, week, _weekday = day.isocalendar()
    return f"{year}-W{week:02d}"


def daily_store_key(day: date | str) -> str:
    stamp = day.isoformat() if isinstance(day, date) else str(day)
    return f"{REMOTE_PREFIX}daily:{stamp}"


def weekly_store_key(week_id: str) -> str:
    return f"{REMOTE_PREFIX}weekly:{str(week_id)}"


class MarketCommentaryOnlyWriter:
    """Genel Supabase yazıcısını yalnız piyasa-yorumu anahtarlarıyla sınırlar."""

    def __init__(self, store: Any):
        self._store = store

    @property
    def writable(self) -> bool:
        return bool(getattr(self._store, "writable", False))

    def upsert(self, store_key: str, payload: Any) -> bool:
        if not str(store_key).startswith(REMOTE_PREFIX):
            raise ValueError("Bu yazıcı yalnız market-commentary anahtarlarını kabul eder")
        if not self.writable:
            return False
        return bool(self._store.upsert(store_key, payload))

    def get_many(self, keys: Iterable[str]):
        values = list(keys)
        if any(not str(key).startswith(REMOTE_PREFIX) for key in values):
            raise ValueError("Bu yazıcı yalnız market-commentary anahtarlarını okuyabilir")
        return self._store.get_many(values)


class MarketCommentaryRepository:
    """Tarihli raporları diske atomik yazar, Supabase'i isteğe bağlı uzak kopya yapar."""

    def __init__(
        self,
        data_dir: str | os.PathLike[str] | None = None,
        *,
        remote_reader: Any = None,
        remote_writer: Any = None,
    ) -> None:
        self.data_dir = Path(data_dir or config.DATA_DIR)
        self.root = self.data_dir / "market_commentary"
        self.daily_dir = self.root / "daily"
        self.weekly_dir = self.root / "weekly"
        self.remote_reader = remote_reader
        self.remote_writer = remote_writer

    def _daily_path(self, day: date | str) -> Path:
        stamp = day.isoformat() if isinstance(day, date) else str(day)
        return self.daily_dir / f"{stamp}.json"

    def _weekly_path(self, week_id: str) -> Path:
        return self.weekly_dir / f"{week_id}.json"

    @staticmethod
    def _read_json(path: Path) -> dict[str, Any] | None:
        try:
            with path.open(encoding="utf-8") as stream:
                value = json.load(stream)
        except FileNotFoundError:
            return None
        except (OSError, ValueError, UnicodeError) as exc:
            logger.warning("Piyasa yorum arşivi okunamadı (%s)", type(exc).__name__)
            return None
        return value if isinstance(value, dict) else None

    @staticmethod
    def _write_json(path: Path, value: Mapping[str, Any]) -> bool:
        temp_path = None
        try:
            path.parent.mkdir(parents=True, exist_ok=True)
            fd, temp_path = tempfile.mkstemp(
                prefix=f".{path.name}.", suffix=".tmp", dir=str(path.parent)
            )
            with os.fdopen(fd, "w", encoding="utf-8") as stream:
                json.dump(value, stream, ensure_ascii=False, indent=2, default=str)
                stream.flush()
                os.fsync(stream.fileno())
            os.replace(temp_path, path)
            return True
        except Exception as exc:  # noqa: BLE001 - rapor kaydı ana döngüyü durdurmaz
            logger.warning("Piyasa yorum arşivi yazılamadı (%s)", type(exc).__name__)
            return False
        finally:
            if temp_path:
                try:
                    os.remove(temp_path)
                except FileNotFoundError:
                    pass
                except OSError:
                    logger.debug("Piyasa yorum geçici dosyası temizlenemedi")

    def _remote_get(self, keys: list[str]) -> dict[str, Any]:
        if self.remote_reader is None or not keys:
            return {}
        try:
            rows = self.remote_reader.get_many(keys)
        except Exception as exc:  # noqa: BLE001 - yerel arşiv yeterli kalır
            logger.debug("Piyasa yorum Supabase okuması başarısız (%s)", type(exc).__name__)
            return {}
        return rows if isinstance(rows, dict) else {}

    def _remote_save(self, key: str, report: Mapping[str, Any]) -> bool:
        if self.remote_writer is None or not getattr(self.remote_writer, "writable", False):
            return False
        try:
            return bool(self.remote_writer.upsert(key, dict(report)))
        except Exception as exc:  # noqa: BLE001 - yerel rapor yine kaydedilmiştir
            logger.warning("Piyasa yorum Supabase yedeği yazılamadı (%s)", type(exc).__name__)
            return False

    @staticmethod
    def _newer(first: dict[str, Any] | None, second: dict[str, Any] | None) -> dict[str, Any] | None:
        if first is None:
            return second
        if second is None:
            return first
        a = str(first.get("as_of") or first.get("generated_at") or "")
        b = str(second.get("as_of") or second.get("generated_at") or "")
        return second if b > a else first

    def load_daily(self, day: date | str) -> dict[str, Any] | None:
        stamp = day.isoformat() if isinstance(day, date) else str(day)
        local = self._read_json(self._daily_path(stamp))
        if not isinstance(local, dict) or local.get("date") != stamp:
            local = None
        key = daily_store_key(stamp)
        remote = self._remote_get([key]).get(key)
        if not isinstance(remote, dict) or remote.get("date") != stamp:
            remote = None
        return self._newer(local, remote)

    def save_daily(self, report: Mapping[str, Any]) -> dict[str, bool]:
        if not isinstance(report, Mapping) or not report.get("date"):
            return {"ok": False, "local": False, "remote": False}
        local_ok = self._write_json(self._daily_path(str(report["date"])), report)
        remote_ok = self._remote_save(daily_store_key(str(report["date"])), report)
        return {"ok": bool(local_ok or remote_ok), "local": local_ok, "remote": remote_ok}

    def list_daily_reports(
        self,
        start: date | None = None,
        end: date | None = None,
        *,
        remote_lookback_days: int = 120,
    ) -> list[dict[str, Any]]:
        local_reports: dict[str, dict[str, Any]] = {}
        try:
            paths = list(self.daily_dir.glob("*.json"))
        except OSError:
            paths = []
        for path in paths:
            if start is not None and path.stem < start.isoformat():
                continue
            if end is not None and path.stem > end.isoformat():
                continue
            report = self._read_json(path)
            if isinstance(report, dict) and report.get("date") == path.stem:
                local_reports[path.stem] = report

        if start is not None and end is not None:
            days: list[date] = []
            cursor = start
            while cursor <= end:
                days.append(cursor)
                cursor += timedelta(days=1)
        else:
            end_day = end or datetime.now(config.ISTANBUL_TZ).date()
            start_day = start or (end_day - timedelta(days=max(1, int(remote_lookback_days))))
            days = []
            cursor = start_day
            while cursor <= end_day:
                days.append(cursor)
                cursor += timedelta(days=1)
        keys = [daily_store_key(day) for day in days]
        remote = self._remote_get(keys)
        for day in days:
            key, stamp = daily_store_key(day), day.isoformat()
            report = remote.get(key)
            if isinstance(report, dict) and report.get("date") == stamp:
                local_reports[stamp] = self._newer(local_reports.get(stamp), report) or report

        return [local_reports[key] for key in sorted(local_reports)]

    def latest_daily(self, *, before: date | None = None, lookback_days: int = 30) -> dict[str, Any] | None:
        end = (
            before - timedelta(days=1)
            if before is not None
            else datetime.now(config.ISTANBUL_TZ).date()
        )
        reports = self.list_daily_reports(end=end, remote_lookback_days=lookback_days)
        return reports[-1] if reports else None

    def load_weekly(self, week_id: str) -> dict[str, Any] | None:
        local = self._read_json(self._weekly_path(week_id))
        if not isinstance(local, dict) or local.get("week_id") != week_id:
            local = None
        key = weekly_store_key(week_id)
        remote = self._remote_get([key]).get(key)
        if not isinstance(remote, dict) or remote.get("week_id") != week_id:
            remote = None
        return self._newer(local, remote)

    def save_weekly(self, report: Mapping[str, Any]) -> dict[str, bool]:
        if not isinstance(report, Mapping) or not report.get("week_id"):
            return {"ok": False, "local": False, "remote": False}
        week_id = str(report["week_id"])
        local_ok = self._write_json(self._weekly_path(week_id), report)
        remote_ok = self._remote_save(weekly_store_key(week_id), report)
        return {"ok": bool(local_ok or remote_ok), "local": local_ok, "remote": remote_ok}

    def latest_weekly_before(
        self,
        day: date,
        *,
        weeks: int = 16,
    ) -> dict[str, Any] | None:
        current_monday = day - timedelta(days=day.weekday())
        week_ids: list[str] = []
        for offset in range(1, max(1, int(weeks)) + 1):
            monday = current_monday - timedelta(weeks=offset)
            week_ids.append(f"{monday.isocalendar().year}-W{monday.isocalendar().week:02d}")
        local: dict[str, dict[str, Any]] = {}
        for week_id in week_ids:
            report = self._read_json(self._weekly_path(week_id))
            if isinstance(report, dict) and report.get("week_id") == week_id:
                local[week_id] = report
        keys = [weekly_store_key(week_id) for week_id in week_ids]
        remote = self._remote_get(keys)
        for week_id, key in zip(week_ids, keys):
            report = remote.get(key)
            if isinstance(report, dict) and report.get("week_id") == week_id:
                local[week_id] = self._newer(local.get(week_id), report) or report
        for week_id in week_ids:
            if week_id in local:
                return local[week_id]
        return None

    def latest_weekly(
        self,
        *,
        lookback_weeks: int = 16,
        as_of: date | None = None,
    ) -> dict[str, Any] | None:
        today = as_of or datetime.now(config.ISTANBUL_TZ).date()
        current_monday = today - timedelta(days=today.weekday())
        week_ids = [
            f"{(monday := current_monday - timedelta(weeks=offset)).isocalendar().year}-W{monday.isocalendar().week:02d}"
            for offset in range(max(1, int(lookback_weeks)) + 1)
        ]
        local: dict[str, dict[str, Any]] = {}
        for week_id in week_ids:
            report = self._read_json(self._weekly_path(week_id))
            if isinstance(report, dict) and report.get("week_id") == week_id:
                local[week_id] = report
        keys = [weekly_store_key(week_id) for week_id in week_ids]
        remote = self._remote_get(keys)
        for week_id, key in zip(week_ids, keys):
            report = remote.get(key)
            if isinstance(report, dict) and report.get("week_id") == week_id:
                local[week_id] = self._newer(local.get(week_id), report) or report
        for week_id in week_ids:
            if week_id in local:
                return local[week_id]
        return None
