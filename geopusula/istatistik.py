"""İstatistik yardımcıları."""

from __future__ import annotations

from math import sqrt


def wilson(k: int, n: int, z: float = 1.96) -> tuple[float, float]:
    """Bir oran için Wilson skor güven aralığı (varsayılan %95, z = 1,96).

    k: başarı sayısı (ör. markanın geçtiği cevap sayısı), n: deneme sayısı (toplam cevap).
    n == 0 ise (0.0, 0.0) döner. Sınırlar [0, 1] aralığına kırpılır.
    """
    if n <= 0:
        return (0.0, 0.0)
    if not 0 <= k <= n:
        raise ValueError(f"k, 0 ile n arasında olmalı (k={k}, n={n}).")
    p = k / n
    z2 = z * z
    payda = 1 + z2 / n
    merkez = (p + z2 / (2 * n)) / payda
    yari = z * sqrt(p * (1 - p) / n + z2 / (4 * n * n)) / payda
    alt = 0.0 if k == 0 else max(0.0, merkez - yari)
    ust = 1.0 if k == n else min(1.0, merkez + yari)
    return (alt, ust)
