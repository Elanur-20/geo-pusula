"""Anthropic (Claude) sağlayıcısı (Messages API).

# Doküman: https://platform.claude.com/docs/en/agents-and-tools/tool-use/web-search-tool, erişim tarihi 2026-12-12
# Doküman: https://platform.claude.com/docs/en/about-claude/pricing, erişim tarihi 2026-12-12

  * arama=False -> Claude kendi bilgisiyle cevap verir.
  * arama=True  -> `web_search_20260318` sunucu aracı açılır (Türkiye konumuyla, cevap başına en çok 5 arama).
                   Kaynaklar cevaptaki `web_search_result_location` atıflarından, atıf yoksa arama
                   sonuçlarından alınır. Faturalı arama sayısı `usage.server_tool_use.web_search_requests`.

Claude Opus 5.5'te düşünme kapatılamaz; derinlik `effort` ile ayarlanır (modelin varsayılanı olan
'medium' açıkça gönderilir). Güvenlik sınıflandırıcısı nadiren bir isteği reddederse, sunucu tarafı
yedek model (`fallbacks: "default"`) aynı isteği başka bir modelle cevaplar; cevabı üreten model
Cevap.model alanına yazılır ve rapor/trend bunu ayrı seri olarak gösterir.
"""

from __future__ import annotations

import time

from . import eksik_paket
from .base import SISTEM_TALIMATI, Cevap, Kaynak, Saglayici, kaynak_ekle, sozluk
from .yeniden_dene import yeniden_dene

ARAMA_ARACI = {
    "type": "web_search_20260318",
    "name": "web_search",
    "max_uses": 5,
    "user_location": {"type": "approximate", "country": "TR", "timezone": "Europe/Istanbul"},
}
YEDEK_BETA = "server-side-fallback-2026-07-01"
AZAMI_DEVAM = 5  # uzun aramalı turlarda pause_turn sonrası en çok bu kadar devam isteği


class AnthropicSaglayici(Saglayici):
    ad = "anthropic"

    def __init__(self, model: str, arama: bool = False, azami_deneme: int = 5, effort: str = "medium"):
        try:
            import anthropic
        except ImportError as e:
            raise eksik_paket("anthropic", "anthropic") from e
        self._anthropic = anthropic
        try:
            # Kimlik: ANTHROPIC_API_KEY ya da `ant auth login` ile kaydedilmiş profil (SDK kendisi bulur).
            self.client = anthropic.Anthropic(max_retries=0)
        except anthropic.AnthropicError as e:
            raise SystemExit(_KIMLIK_MESAJI) from e
        self.model = model
        self.arama = arama
        self.azami_deneme = azami_deneme
        self.effort = effort

    def sor(self, soru: str) -> Cevap:
        mesajlar: list[dict] = [{"role": "user", "content": soru}]
        istek: dict = {
            "model": self.model,
            "max_tokens": 16000,
            "system": SISTEM_TALIMATI,
            "output_config": {"effort": self.effort},
            "betas": [YEDEK_BETA],
            "fallbacks": "default",
        }
        if self.arama:
            istek["tools"] = [ARAMA_ARACI]

        basla = time.perf_counter()
        yanitlar: list[dict] = []
        for _ in range(AZAMI_DEVAM + 1):
            try:
                yanit = yeniden_dene(
                    lambda m=mesajlar: self.client.beta.messages.create(messages=m, **istek),
                    azami_deneme=self.azami_deneme,
                )
            except self._anthropic.AuthenticationError as e:
                raise SystemExit(_KIMLIK_MESAJI) from e
            yanitlar.append(sozluk(yanit))
            if yanit.stop_reason != "pause_turn":
                break
            # Duraklatılan tur: asistan içeriği değiştirilmeden geri gönderilir, model kaldığı yerden sürer.
            mesajlar = [*mesajlar, {"role": "assistant", "content": yanit.content}]
        return cevaptan_donustur(yanitlar, int((time.perf_counter() - basla) * 1000))


_KIMLIK_MESAJI = (
    "Anthropic kimlik bilgisi bulunamadı ya da geçersiz. İki yol var:\n"
    "  1) Tarayıcıyla giriş: ant auth login   (Claude Console hesabı; anahtar oluşturmak gerekmez)\n"
    "  2) .env dosyasına ya da ortam değişkenine ANTHROPIC_API_KEY ekleyin: "
    "https://platform.claude.com/settings/keys"
)


def cevaptan_donustur(yanitlar: list[dict] | dict, sure_ms: int = 0) -> Cevap:
    """Bir turu oluşturan yanıtları (pause_turn ile bölünmüşse birden çok) Cevap'a çevirir."""
    if isinstance(yanitlar, dict):
        yanitlar = [yanitlar]
    metinler: list[str] = []
    atiflar: list[Kaynak] = []
    sonuclar: list[Kaynak] = []
    sorgular: list[str] = []
    girdi = cikti = arama = 0
    for d in yanitlar:
        for blok in d.get("content") or []:
            tur = blok.get("type")
            if tur == "text":
                metinler.append(blok.get("text") or "")
                for atif in blok.get("citations") or []:
                    if atif.get("type") == "web_search_result_location":
                        kaynak_ekle(atiflar, atif.get("url"), atif.get("title"))
            elif tur == "server_tool_use" and blok.get("name") == "web_search":
                q = (blok.get("input") or {}).get("query")
                if q and q not in sorgular:
                    sorgular.append(q)
            elif tur == "web_search_tool_result":
                icerik = blok.get("content")
                if isinstance(icerik, list):  # hata durumunda liste değil, tek bir hata nesnesidir
                    for sonuc in icerik:
                        kaynak_ekle(sonuclar, sonuc.get("url"), sonuc.get("title"))
        kullanim = d.get("usage") or {}
        girdi += kullanim.get("input_tokens") or 0
        cikti += kullanim.get("output_tokens") or 0
        arama += (kullanim.get("server_tool_use") or {}).get("web_search_requests") or 0
    return Cevap(
        metin="".join(metinler),
        kaynaklar=atiflar or sonuclar,
        arama_sorgulari=sorgular,
        girdi_token=girdi,
        cikti_token=cikti,
        sure_ms=sure_ms,
        arama_sayisi=arama,
        model=yanitlar[-1].get("model") if yanitlar else None,
    )
