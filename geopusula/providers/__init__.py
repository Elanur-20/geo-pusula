"""Yapay zekâ sağlayıcıları. SDK'ları yalnız kullanılan sağlayıcı için içe aktarılır."""

from __future__ import annotations

from .base import Saglayici

SAGLAYICI_ADLARI = ("gemini", "openai", "perplexity", "anthropic")


def eksik_paket(paket: str, ek: str | None = None) -> SystemExit:
    """İsteğe bağlı SDK eksikse kurulum komutunu gösteren çıkış."""
    komut = f'pip install "geo-pusula[{ek}]"   (ya da: pip install {paket})' if ek else f"pip install {paket}"
    return SystemExit(f"'{paket}' paketi yüklü değil. Kurmak için:\n  {komut}")


def olustur(ad: str, model: str, arama: bool) -> Saglayici:
    """Ada göre sağlayıcı nesnesi. Modül özniteliği çağrı anında okunur (testler sahte sınıf koyabilir)."""
    if ad == "gemini":
        from . import gemini

        return gemini.GeminiSaglayici(model, arama=arama)
    if ad == "openai":
        from . import openai_saglayici

        return openai_saglayici.OpenAISaglayici(model, arama=arama)
    if ad == "perplexity":
        from . import perplexity

        return perplexity.PerplexitySaglayici(model, arama=arama)
    if ad == "anthropic":
        from . import anthropic_saglayici

        return anthropic_saglayici.AnthropicSaglayici(model, arama=arama)
    raise ValueError(f"Bilinmeyen sağlayıcı: {ad}. Geçerli: {', '.join(SAGLAYICI_ADLARI)}")
