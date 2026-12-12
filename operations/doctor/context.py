"""Çağrı anında verilen dar Doctor bağımlılık sözleşmeleri.

CLI modülü bu protokolleri yapısal olarak karşılar. Alt modüller deploy_check'i
import etmez; root/callback kopyası saklamaz. Böylece eski girişlerin yamalanması
ve CLI'nin __main__ olarak çalışması aynı yoldan desteklenir.
"""
from pathlib import Path
from typing import Any, Callable, Protocol


class ReportContext(Protocol):
    OK: str
    WARN: str
    FAIL: str

    def satir(self, seviye: str, baslik: str, detay: str = "") -> None: ...
    def bolum(self, baslik: str) -> None: ...


class LocalContext(ReportContext, Protocol):
    REPO_ROOT: Path
    metadata: Any  # importlib.metadata modülü; version ve PackageNotFoundError


class GraphicsContext(ReportContext, Protocol):
    _kisa: Callable[..., str]
    otomatik_grafik_acik: Callable[..., bool]
    _direnc_dumanini_raporla: Callable[..., None]
    _kontrol_grafik_uretim: Callable[..., None]
