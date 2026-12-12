"""Gerçek token ve arama sayılarından maliyet hesaplar."""

from __future__ import annotations

from dataclasses import dataclass

from .analyzer import Analiz
from .config import Fiyat


@dataclass
class Maliyet:
    token_usd: float
    arama_usd: float
    toplam_usd: float
    sorgu_basi_usd: float
    ucretsiz_aramayla_usd: float  # aylık ücretsiz arama kotası düşüldüğünde


def hesapla(a: Analiz, f: Fiyat) -> Maliyet:
    token = a.girdi_token / 1e6 * f.girdi_1m_token + a.cikti_token / 1e6 * f.cikti_1m_token
    arama = a.arama_sorgusu / 1000 * f.arama_1000_sorgu
    ucretli_arama = max(0, a.arama_sorgusu - f.aylik_ucretsiz_arama) / 1000 * f.arama_1000_sorgu
    toplam = token + arama
    return Maliyet(
        token_usd=token,
        arama_usd=arama,
        toplam_usd=toplam,
        sorgu_basi_usd=toplam / a.toplam_cevap if a.toplam_cevap else 0.0,
        ucretsiz_aramayla_usd=token + ucretli_arama,
    )
