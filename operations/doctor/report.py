"""Tek rapor sayacı ve mevcut insan-okur çıktı biçimi.

Sayaç her rapora özeldir. Çıktı anında print kullanılır; stdout yakalama veya
CLI yönlendirmesi import anında bağlanmış bir stream nedeniyle kaybolmaz.
"""
from dataclasses import dataclass, field

OK = "OK  "
WARN = "UYARI"
FAIL = "HATA"


@dataclass
class DoctorReport:
    counts: dict[str, int] = field(default_factory=lambda: {OK: 0, WARN: 0, FAIL: 0})

    def satir(self, seviye: str, baslik: str, detay: str = "") -> None:
        self.counts[seviye] = self.counts.get(seviye, 0) + 1
        isaret = {OK: "✅", WARN: "⚠️ ", FAIL: "❌"}[seviye]
        metin = f"{isaret} [{seviye}] {baslik}"
        if detay:
            metin += f"\n           {detay}"
        print(metin)

    def bolum(self, baslik: str) -> None:
        print()
        print("=" * 72)
        print(baslik)
        print("=" * 72)
