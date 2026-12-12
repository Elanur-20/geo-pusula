"""Gerçek token ve arama sayılarından maliyet hesaplar."""

from __future__ import annotations

from dataclasses import dataclass

from .analyzer import Analiz
from .config import Fiyat
from .providers.base import Cevap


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


def tek_cevap_maliyeti(c: Cevap, f: Fiyat) -> float:
    """Tek bir cevabın ücretli katman fiyatıyla maliyeti (ücretsiz kota düşülmeden; bütçe için temkinli)."""
    return (
        c.girdi_token / 1e6 * f.girdi_1m_token
        + c.cikti_token / 1e6 * f.cikti_1m_token
        + c.faturali_arama / 1000 * f.arama_1000_sorgu
    )


@dataclass
class Tahmin:
    sorgu_sayisi: int
    girdi_token: int
    cikti_token: int
    arama_sayisi: float
    token_usd: float
    arama_usd: float
    toplam_usd: float  # ücretli katman fiyatıyla, kota düşülmeden
    ucretsiz_kotayla_usd: float  # aylık ücretsiz arama kotası düşülünce
    kaynak: str  # tahminin dayanağı: "önceki ölçüm #3" ya da "yapılandırmadaki varsayılan"

    @property
    def sorgu_basi_usd(self) -> float:
        return self.toplam_usd / self.sorgu_sayisi if self.sorgu_sayisi else 0.0


def tahmin_et(
    sorgu_sayisi: int,
    girdi_basi: float,
    cikti_basi: float,
    arama_basi: float,
    f: Fiyat,
    kaynak: str,
) -> Tahmin:
    """Ölçüm yapılmadan önce tahmini token, arama ve maliyet."""
    girdi = round(girdi_basi * sorgu_sayisi)
    cikti = round(cikti_basi * sorgu_sayisi)
    arama = arama_basi * sorgu_sayisi
    token_usd = girdi / 1e6 * f.girdi_1m_token + cikti / 1e6 * f.cikti_1m_token
    arama_usd = arama / 1000 * f.arama_1000_sorgu
    ucretli_arama = max(0.0, arama - f.aylik_ucretsiz_arama) / 1000 * f.arama_1000_sorgu
    return Tahmin(
        sorgu_sayisi=sorgu_sayisi,
        girdi_token=girdi,
        cikti_token=cikti,
        arama_sayisi=arama,
        token_usd=token_usd,
        arama_usd=arama_usd,
        toplam_usd=token_usd + arama_usd,
        ucretsiz_kotayla_usd=token_usd + ucretli_arama,
        kaynak=kaynak,
    )


def topla(parcalar: list[Maliyet], toplam_cevap: int) -> Maliyet:
    """Sağlayıcı başına maliyetleri (her biri kendi fiyatıyla hesaplanmış) tek tabloda toplar."""
    token = sum(p.token_usd for p in parcalar)
    arama = sum(p.arama_usd for p in parcalar)
    return Maliyet(
        token_usd=token,
        arama_usd=arama,
        toplam_usd=token + arama,
        sorgu_basi_usd=(token + arama) / toplam_cevap if toplam_cevap else 0.0,
        ucretsiz_aramayla_usd=sum(p.ucretsiz_aramayla_usd for p in parcalar),
    )


def tahminleri_topla(parcalar: list[Tahmin], kaynak: str) -> Tahmin:
    return Tahmin(
        sorgu_sayisi=sum(t.sorgu_sayisi for t in parcalar),
        girdi_token=sum(t.girdi_token for t in parcalar),
        cikti_token=sum(t.cikti_token for t in parcalar),
        arama_sayisi=sum(t.arama_sayisi for t in parcalar),
        token_usd=sum(t.token_usd for t in parcalar),
        arama_usd=sum(t.arama_usd for t in parcalar),
        toplam_usd=sum(t.toplam_usd for t in parcalar),
        ucretsiz_kotayla_usd=sum(t.ucretsiz_kotayla_usd for t in parcalar),
        kaynak=kaynak,
    )
