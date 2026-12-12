"""Tüm yapay zekâ sağlayıcılarının ortak arayüzü."""

from __future__ import annotations

from dataclasses import dataclass, field
from urllib.parse import urlparse

# Tüm sağlayıcılara aynı sistem talimatı verilir; karşılaştırma ancak böyle adil olur.
SISTEM_TALIMATI = (
    "Türkiye'deki bir tüketicinin sorusunu yanıtlıyorsun. "
    "Somut marka veya işletme adları vererek, kısa ve öneri odaklı cevap ver."
)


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
    # Faturalanan arama sayısı. None ise sorgu sayısı kullanılır (Gemini her sorguyu ayrı faturalar).
    # Bir aramada birden çok sorgu çalıştıran sağlayıcılar (Perplexity) bunu ayrıca bildirir.
    arama_sayisi: int | None = None
    model: str | None = None  # cevabı fiilen üreten model (yedek modele düşülürse farklı olabilir)

    @property
    def faturali_arama(self) -> int:
        return self.arama_sayisi if self.arama_sayisi is not None else len(self.arama_sorgulari)


def alan_adi_bul(url: str) -> str:
    """URL'den 'www.' öneki atılmış, küçük harfli alan adı."""
    return urlparse(url).netloc.lower().removeprefix("www.")


def kaynak_ekle(kaynaklar: list[Kaynak], url: str | None, baslik: str | None) -> None:
    """Aynı URL'yi bir kez ekler."""
    if url and all(k.url != url for k in kaynaklar):
        kaynaklar.append(Kaynak(baslik=baslik or "", url=url, alan_adi=alan_adi_bul(url)))


def sozluk(yanit) -> dict:
    """SDK yanıt nesnesini (pydantic) ya da sözlüğü düz sözlüğe çevirir; ayrıştırıcılar yalnız sözlükle çalışır."""
    if isinstance(yanit, dict):
        return yanit
    if hasattr(yanit, "model_dump"):
        return yanit.model_dump(mode="json")
    if hasattr(yanit, "to_dict"):
        return yanit.to_dict()
    raise TypeError(f"Yanıt sözlüğe çevrilemedi: {type(yanit).__name__}")


class Saglayici:
    ad = "temel"

    def sor(self, soru: str) -> Cevap:  # pragma: no cover - arayüz
        raise NotImplementedError
