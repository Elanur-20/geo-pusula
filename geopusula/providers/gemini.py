"""Google Gemini API sağlayıcısı.

İki çalışma biçimi vardır:
  * arama=False -> Modelin kendi bilgisiyle cevap verir. Ücretsiz katmanda çalışır.
  * arama=True  -> "Grounding with Google Search" açılır; cevap güncel web
                   sonuçlarına dayanır ve kaynak siteler döner. Ücretli katman
                   (faturalandırma) gerektirir; ayda 5.000 arama ücretsizdir.
"""

from __future__ import annotations

import os
import time
from urllib.parse import urlparse

from .base import Cevap, Kaynak, Saglayici

SISTEM_TALIMATI = (
    "Türkiye'deki bir tüketicinin sorusunu yanıtlıyorsun. "
    "Somut marka veya işletme adları vererek, kısa ve öneri odaklı cevap ver."
)


class GeminiSaglayici(Saglayici):
    ad = "gemini"

    def __init__(self, model: str, arama: bool = False, api_anahtari: str | None = None, azami_deneme: int = 5):
        try:
            from google import genai
            from google.genai import types
        except ImportError as e:  # pragma: no cover
            raise SystemExit("google-genai paketi yüklü değil: pip install google-genai") from e

        anahtar = api_anahtari or os.getenv("GEMINI_API_KEY") or os.getenv("GOOGLE_API_KEY")
        if not anahtar:
            raise SystemExit(
                "GEMINI_API_KEY bulunamadı. Çalıştığınız klasördeki .env dosyasına ekleyin "
                "ya da ortam değişkeni tanımlayın.\n"
                "Anahtar almak için: https://aistudio.google.com/apikey"
            )
        self._types = types
        self.client = genai.Client(api_key=anahtar)
        self.model = model
        self.arama = arama
        self.azami_deneme = azami_deneme
        araclar = [types.Tool(google_search=types.GoogleSearch())] if arama else None
        self.config = types.GenerateContentConfig(system_instruction=SISTEM_TALIMATI, tools=araclar)

    def sor(self, soru: str) -> Cevap:
        from google.genai import errors

        bekle = 5.0
        for deneme in range(1, self.azami_deneme + 1):
            basla = time.perf_counter()
            try:
                yanit = self.client.models.generate_content(model=self.model, contents=soru, config=self.config)
                return cevaptan_donustur(yanit, int((time.perf_counter() - basla) * 1000))
            except errors.APIError as e:
                kod = getattr(e, "code", None)
                if kod in (429, 500, 503) and deneme < self.azami_deneme:
                    print(
                        f"  ! API {kod} döndü, {bekle:.0f} sn bekleyip tekrar deneniyor ({deneme}/{self.azami_deneme})"
                    )
                    time.sleep(bekle)
                    bekle *= 2
                    continue
                if kod == 400 and self.arama:
                    raise SystemExit(
                        f"API hatası: {e}\nGoogle arama özelliği ücretsiz katmanda kullanılamaz. "
                        "Ya projede faturalandırmayı açın ya da 'arama: false' ile çalıştırın."
                    ) from e
                raise
        raise RuntimeError("Beklenmeyen durum")  # pragma: no cover


def _alan_adi(url: str, baslik: str, alan: str | None) -> str:
    if alan:
        return alan.lower().removeprefix("www.")
    host = urlparse(url).netloc.lower().removeprefix("www.")
    # Google, kaynak URL'lerini yönlendirme adresi olarak verir; asıl alan adı başlıktadır.
    if "vertexaisearch" in host or "google" in host:
        return (baslik or host).lower().removeprefix("www.")
    return host


def cevaptan_donustur(yanit, sure_ms: int = 0) -> Cevap:
    """SDK yanıt nesnesini sağlayıcıdan bağımsız Cevap nesnesine çevirir."""
    metin = getattr(yanit, "text", None) or ""
    kaynaklar: list[Kaynak] = []
    sorgular: list[str] = []
    adaylar = getattr(yanit, "candidates", None) or []
    if adaylar:
        gm = getattr(adaylar[0], "grounding_metadata", None)
        if gm:
            sorgular = [q for q in (gm.web_search_queries or []) if q]
            for parca in gm.grounding_chunks or []:
                web = getattr(parca, "web", None)
                if web and web.uri:
                    kaynaklar.append(
                        Kaynak(
                            baslik=web.title or "",
                            url=web.uri,
                            alan_adi=_alan_adi(web.uri, web.title or "", getattr(web, "domain", None)),
                        )
                    )
    kullanim = getattr(yanit, "usage_metadata", None)
    girdi = (getattr(kullanim, "prompt_token_count", 0) or 0) if kullanim else 0
    cikti = 0
    if kullanim:
        cikti = (getattr(kullanim, "candidates_token_count", 0) or 0) + (
            getattr(kullanim, "thoughts_token_count", 0) or 0
        )
    return Cevap(
        metin=metin,
        kaynaklar=kaynaklar,
        arama_sorgulari=sorgular,
        girdi_token=girdi,
        cikti_token=cikti,
        sure_ms=sure_ms,
    )
