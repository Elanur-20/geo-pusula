"""Geçici API hatalarında (hız sınırı, sunucu hatası, bağlantı kopması) üstel bekleyerek yeniden dener."""

from __future__ import annotations

import time
from collections.abc import Callable
from typing import TypeVar

T = TypeVar("T")

GECICI_KODLAR = {408, 409, 429, 500, 502, 503, 504, 529}
GECICI_SINIFLAR = {"APIConnectionError", "APITimeoutError", "ConnectionError", "TimeoutError"}


def durum_kodu(e: BaseException) -> int | None:
    """SDK hatasından HTTP durum kodu (OpenAI/Anthropic/Perplexity: status_code, Google: code)."""
    for alan in ("status_code", "code"):
        kod = getattr(e, alan, None)
        if isinstance(kod, int):
            return kod
    return None


def gecici_mi(e: BaseException) -> bool:
    if durum_kodu(e) in GECICI_KODLAR:
        return True
    return any(sinif.__name__ in GECICI_SINIFLAR for sinif in type(e).__mro__)


def yeniden_dene(
    islem: Callable[[], T],
    azami_deneme: int = 5,
    ilk_bekleme: float = 5.0,
    gecici: Callable[[BaseException], bool] = gecici_mi,
    uyu: Callable[[float], None] = time.sleep,
) -> T:
    """`islem`i çağırır; geçici hatada 5, 10, 20... sn bekleyip en çok `azami_deneme` kez dener.

    Kalıcı hatalar (ör. 400, 401) ve son denemedeki hata olduğu gibi yükseltilir.
    """
    bekle = ilk_bekleme
    for deneme in range(1, azami_deneme + 1):
        try:
            return islem()
        except Exception as e:
            if deneme >= azami_deneme or not gecici(e):
                raise
            kod = durum_kodu(e)
            neden = f"API {kod}" if kod else type(e).__name__
            print(f"  ! {neden} döndü, {bekle:.0f} sn bekleyip tekrar deneniyor ({deneme}/{azami_deneme})")
            uyu(bekle)
            bekle *= 2
    raise RuntimeError("Beklenmeyen durum")  # pragma: no cover
