from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol

@dataclass(frozen=True, slots=True)
class AIAttemptRecord:
    """Tek bir sağlayıcı denemesinin özet kaydı (gizli anahtar içermez)."""

    provider: str
    model: str | None
    ok: bool
    outcome: str
    http_status: int | None
    wait_events: int
    elapsed_s: float
    detail: str | None = None


@dataclass(frozen=True, slots=True)
class AIAskResult:
    """Sıralı AI istemci zincirinin kesin sonucu."""

    ok: bool
    text: str | None
    provider: str | None
    model: str | None
    fallback_to_normal_alarm: bool
    total_elapsed_s: float
    attempts: tuple[AIAttemptRecord, ...]


AIClientResult = AIAskResult


class AIProviderClient(Protocol):
    """Zincirdeki her tekil AI sağlayıcısının ortak arayüzü."""

    name: str
    model: str | None

    def ask(
        self,
        prompt: str,
        *,
        system: str | None = None,
        model: str | None = None,
        max_wall_seconds: float | None = None,
    ) -> tuple[str | None, AIAttemptRecord]:
        ...


class ModelCatalogError(RuntimeError):
    """`/models` başarısızlığı; sır veya ham yanıt metni taşımaz."""

    def __init__(self, outcome: str, http_status: int | None = None) -> None:
        super().__init__(outcome)
        self.outcome = str(outcome)
        self.http_status = http_status
