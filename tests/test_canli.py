"""Gerçek API'ye giden duman testleri. Varsayılan olarak ÇALIŞMAZ (ücretli olabilir).

Çalıştırmak için ilgili anahtar tanımlıyken:  pytest -m canli
Her test tek bir kısa soru sorar ve yalnız cevabın ayrıştırılabildiğini denetler.
"""

import os

import pytest

from geopusula.config import VARSAYILAN_SAGLAYICILAR
from geopusula.providers import olustur

pytestmark = pytest.mark.canli

ANAHTARLAR = {
    "gemini": "GEMINI_API_KEY",
    "openai": "OPENAI_API_KEY",
    "perplexity": "PERPLEXITY_API_KEY",
    "anthropic": "ANTHROPIC_API_KEY",
}


@pytest.mark.parametrize("ad", list(ANAHTARLAR))
@pytest.mark.parametrize("arama", [False, True])
def test_canli_tek_soru(ad, arama):
    if not os.getenv(ANAHTARLAR[ad]):
        pytest.skip(f"{ANAHTARLAR[ad]} tanımlı değil")
    s = olustur(ad, VARSAYILAN_SAGLAYICILAR[ad][0], arama)
    c = s.sor("Türkiye'de koşu için hangi spor ayakkabı markalarını önerirsin?")
    assert c.metin.strip() and c.girdi_token > 0 and c.cikti_token > 0
    if arama:
        assert c.faturali_arama >= 0
