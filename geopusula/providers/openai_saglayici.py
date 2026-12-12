"""OpenAI sağlayıcısı (Responses API).

# Doküman: https://developers.openai.com/api/docs/guides/tools-web-search, erişim tarihi 2026-12-12
# Doküman: https://developers.openai.com/api/docs/pricing, erişim tarihi 2026-12-12
# Doküman: https://developers.openai.com/api/docs/models/gpt-6-luna, erişim tarihi 2026-12-12

  * arama=False -> Modelin kendi bilgisiyle cevap verir.
  * arama=True  -> `web_search` aracı açılır. Kaynaklar, cevaptaki `url_citation` işaretlerinden alınır.
                   Her `web_search_call` (arama eylemi) bir faturalı arama sayılır.
"""

from __future__ import annotations

import os
import time

from . import eksik_paket
from .base import SISTEM_TALIMATI, Cevap, Kaynak, Saglayici, kaynak_ekle, sozluk
from .yeniden_dene import yeniden_dene


class OpenAISaglayici(Saglayici):
    ad = "openai"

    def __init__(self, model: str, arama: bool = False, api_anahtari: str | None = None, azami_deneme: int = 5):
        try:
            import openai
        except ImportError as e:
            raise eksik_paket("openai", "openai") from e
        anahtar = api_anahtari or os.getenv("OPENAI_API_KEY")
        if not anahtar:
            raise SystemExit(
                "OPENAI_API_KEY bulunamadı. Çalıştığınız klasördeki .env dosyasına ekleyin "
                "ya da ortam değişkeni tanımlayın.\nAnahtar almak için: https://platform.openai.com/api-keys"
            )
        # Yeniden denemeyi ortak yardımcı yapar; SDK'nın kendi denemesi kapalı.
        self.client = openai.OpenAI(api_key=anahtar, max_retries=0)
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
    """Responses API yanıtını (sözlük) sağlayıcıdan bağımsız Cevap'a çevirir."""
    metinler: list[str] = []
    kaynaklar: list[Kaynak] = []
    sorgular: list[str] = []
    arama = 0
    for oge in d.get("output") or []:
        tur = oge.get("type")
        if tur == "web_search_call":
            eylem = oge.get("action") or {}
            if eylem.get("type", "search") != "search":
                continue  # open_page / find_in_page ayrı arama sayılmaz
            arama += 1
            # Doküman örneği 'query', metni 'queries' diyor; ikisi de okunur.
            for q in [eylem.get("query"), *(eylem.get("queries") or [])]:
                if q and q not in sorgular:
                    sorgular.append(q)
        elif tur == "message":
            for parca in oge.get("content") or []:
                if parca.get("type") != "output_text":
                    continue
                metinler.append(parca.get("text") or "")
                for isaret in parca.get("annotations") or []:
                    if isaret.get("type") == "url_citation":
                        kaynak_ekle(kaynaklar, isaret.get("url"), isaret.get("title"))
    kullanim = d.get("usage") or {}
    return Cevap(
        metin="".join(metinler),
        kaynaklar=kaynaklar,
        arama_sorgulari=sorgular,
        girdi_token=kullanim.get("input_tokens") or 0,
        cikti_token=kullanim.get("output_tokens") or 0,  # akıl yürütme token'ları dahil
        sure_ms=sure_ms,
        arama_sayisi=arama,
        model=d.get("model"),
    )
