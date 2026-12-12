"""Ölçüm yapılandırmasını (YAML) okur ve doğrular."""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

import yaml


@dataclass
class Marka:
    ad: str
    takma_adlar: list[str] = field(default_factory=list)
    alan_adi: str | None = None

    @property
    def tum_adlar(self) -> list[str]:
        return [self.ad, *self.takma_adlar]


@dataclass
class Fiyat:
    """USD cinsinden birim fiyatlar (Gemini API fiyat sayfasından)."""

    girdi_1m_token: float = 0.25
    cikti_1m_token: float = 1.50
    arama_1000_sorgu: float = 14.0
    aylik_ucretsiz_arama: int = 5000


@dataclass
class Ayarlar:
    proje: str
    marka: Marka
    rakipler: list[Marka]
    sorular: list[str]
    model: str = "gemini-3.1-flash-lite"
    tekrar: int = 3
    arama: bool = False
    bekleme_saniye: float = 4.0
    fiyat: Fiyat = field(default_factory=Fiyat)

    @property
    def tum_markalar(self) -> list[Marka]:
        return [self.marka, *self.rakipler]


def _marka(d: dict | str) -> Marka:
    if isinstance(d, str):
        return Marka(ad=d)
    if "ad" not in d:
        raise ValueError(f"Markada 'ad' alanı eksik: {d}")
    return Marka(ad=d["ad"], takma_adlar=list(d.get("takma_adlar") or []), alan_adi=d.get("alan_adi"))


def yukle(yol: str | Path) -> Ayarlar:
    yol = Path(yol)
    if not yol.exists():
        raise FileNotFoundError(f"Yapılandırma dosyası bulunamadı: {yol}")
    veri = yaml.safe_load(yol.read_text(encoding="utf-8")) or {}

    for alan in ("proje", "marka", "sorular"):
        if alan not in veri:
            raise ValueError(f"Yapılandırmada '{alan}' alanı zorunlu.")
    sorular = [s.strip() for s in veri["sorular"] if str(s).strip()]
    if not sorular:
        raise ValueError("En az bir soru gerekli.")

    tekrar = int(veri.get("tekrar", 3))
    if tekrar < 1:
        raise ValueError("'tekrar' en az 1 olmalı.")

    return Ayarlar(
        proje=str(veri["proje"]),
        marka=_marka(veri["marka"]),
        rakipler=[_marka(r) for r in (veri.get("rakipler") or [])],
        sorular=sorular,
        model=veri.get("model", "gemini-3.1-flash-lite"),
        tekrar=tekrar,
        arama=bool(veri.get("arama", False)),
        bekleme_saniye=float(veri.get("bekleme_saniye", 4.0)),
        fiyat=Fiyat(**(veri.get("fiyat") or {})),
    )
