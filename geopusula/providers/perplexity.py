"""Perplexity sağlayıcısı (Agent API, perplexity/sonar modeli).

# Doküman: https://docs.perplexity.ai/docs/agent-api/migrate-from-sonar/how-to.md, erişim tarihi 2026-12-12
# Doküman: https://docs.perplexity.ai/docs/agent-api/tools/web-search.md, erişim tarihi 2026-12-12
# Doküman: https://docs.perplexity.ai/docs/agent-api/models.md, erişim tarihi 2026-12-12
# Doküman: https://docs.perplexity.ai/docs/getting-started/pricing.md, erişim tarihi 2026-12-12

Eski Sonar chat completions uç noktası yerine Agent API kullanılır; Sonar modeli `perplexity/sonar`
adıyla seçilir. Model doğrudan seçildiğinde web araması yalnız `web_search` aracı eklenirse yapılır:
  * arama=False -> araç eklenmez, model kendi bilgisiyle cevap verir.
  * arama=True  -> `web_search` aracı eklenir. Kaynaklar `search_results` çıktısından alınır.
Bir arama çağrısı birden çok sorgu çalıştırabilir; faturalı arama sayısı `usage` içinden okunur.
"""

from __future__ import annotations

import os
import time

from . import eksik_paket
from .base import SISTEM_TALIMATI, Cevap, Kaynak, Saglayici, kaynak_ekle, sozluk
from .yeniden_dene import yeniden_dene


class PerplexitySaglayici(Saglayici):
    ad = "perplexity"

    def __init__(self, model: str, arama: bool = False, api_anahtari: str | None = None, azami_deneme: int = 5):
        try:
            import perplexity
        except ImportError as e:
            raise eksik_paket("perplexityai", "perplexity") from e
        anahtar = api_anahtari or os.getenv("PERPLEXITY_API_KEY")
        if not anahtar:
            raise SystemExit(
                "PERPLEXITY_API_KEY bulunamadı. Çalıştığınız klasördeki .env dosyasına ekleyin "
                "ya da ortam değişkeni tanımlayın.\nAnahtar almak için: https://www.perplexity.ai/account/api"
            )
        self.client = perplexity.Perplexity(api_key=anahtar, max_retries=0)
        self.model = model
        self.arama = arama
        self.azami_deneme = azami_deneme

    def sor(self, soru: str) -> Cevap:
        istek: dict = {"model": self.model, "instructions": SISTEM_TALIMATI, "input": soru}
        if self.arama:
            istek["tools"] = [{"type": "web_search"}]

        def cagir() -> Cevap:
            basla = time.perf_counter()
            yanit = self.client.responses.create(**istek)
            return cevaptan_donustur(sozluk(yanit), int((time.perf_counter() - basla) * 1000))

        return yeniden_dene(cagir, azami_deneme=self.azami_deneme)


def cevaptan_donustur(d: dict, sure_ms: int = 0) -> Cevap:
    """Agent API yanıtını (sözlük) sağlayıcıdan bağımsız Cevap'a çevirir."""
    metinler: list[str] = []
    kaynaklar: list[Kaynak] = []
    sorgular: list[str] = []
    for oge in d.get("output") or []:
        tur = oge.get("type")
        if tur == "search_results":
            for q in oge.get("queries") or []:
                if q and q not in sorgular:
                    sorgular.append(q)
            for sonuc in oge.get("results") or []:
                kaynak_ekle(kaynaklar, sonuc.get("url"), sonuc.get("title"))
        elif tur == "message":
            for parca in oge.get("content") or []:
                if parca.get("type") == "output_text":
                    metinler.append(parca.get("text") or "")
    kullanim = d.get("usage") or {}
    cagri = ((kullanim.get("tool_calls_details") or {}).get("search_web") or {}).get("invocation")
    # Kullanım bilgisi yoksa her search_results çıktısı bir arama sayılır.
    arama = (
        cagri if isinstance(cagri, int) else sum(1 for o in d.get("output") or [] if o.get("type") == "search_results")
    )
    return Cevap(
        metin="".join(metinler) or d.get("output_text") or "",
        kaynaklar=kaynaklar,
        arama_sorgulari=sorgular,
        girdi_token=kullanim.get("input_tokens") or 0,
        cikti_token=kullanim.get("output_tokens") or 0,
        sure_ms=sure_ms,
        arama_sayisi=arama,
        model=d.get("model"),
    )
