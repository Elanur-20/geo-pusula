"""Tüm yapay zekâ sağlayıcılarının ortak arayüzü."""

from __future__ import annotations

from dataclasses import dataclass, field


@dataclass
class Kaynak:
    baslik: str
    url: str
    alan_adi: str


@dataclass
class Cevap:
    metin: str
    kaynaklar: list[Kaynak] = field(default_factory=list)
    arama_sorgulari: list[str] = field(default_factory=list)
    girdi_token: int = 0
    cikti_token: int = 0
    sure_ms: int = 0


class Saglayici:
    ad = "temel"

    def sor(self, soru: str) -> Cevap:  # pragma: no cover - arayüz
        raise NotImplementedError
