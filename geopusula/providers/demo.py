"""API anahtarı olmadan aracı denemek için sahte sağlayıcı.

UYARI: Ürettiği cevaplar GERÇEK DEĞİLDİR. Yalnızca aracın akışını ve raporu
göstermek içindir; sonuçları hiçbir yerde gerçek ölçüm olarak kullanmayın.
"""

from __future__ import annotations

import random

from ..config import Ayarlar
from .base import Cevap, Kaynak, Saglayici

_SITELER = ["ornek-forum.com", "ornek-blog.net", "ornek-karsilastirma.com", "ornek-haber.com.tr", "ornek-pazaryeri.com"]


class DemoSaglayici(Saglayici):
    ad = "demo"

    def __init__(self, ayarlar: Ayarlar, tohum: int = 42):
        self.ayarlar = ayarlar
        self.rng = random.Random(tohum)
        # Her markaya sabit bir "popülerlik" atanır; böylece rapor anlamlı bir dağılım gösterir.
        self.agirlik = {m.ad: self.rng.uniform(0.2, 0.9) for m in ayarlar.tum_markalar}

    def sor(self, soru: str) -> Cevap:
        secilen = [m for m in self.ayarlar.tum_markalar if self.rng.random() < self.agirlik[m.ad]]
        self.rng.shuffle(secilen)
        if secilen:
            satirlar = [f"{i}. {m.ad}: [DEMO] örnek açıklama." for i, m in enumerate(secilen, 1)]
            metin = "[DEMO CEVAP — GERÇEK DEĞİL]\n" + "\n".join(satirlar)
        else:
            metin = "[DEMO CEVAP — GERÇEK DEĞİL] Bu konuda belirli bir marka önermiyorum."
        kaynaklar = []
        if self.ayarlar.arama:
            for site in self.rng.sample(_SITELER, k=self.rng.randint(1, 3)):
                kaynaklar.append(Kaynak(baslik=site, url=f"https://{site}/demo", alan_adi=site))
        return Cevap(
            metin=metin,
            kaynaklar=kaynaklar,
            arama_sorgulari=[soru] if self.ayarlar.arama else [],
            girdi_token=self.rng.randint(40, 80),
            cikti_token=self.rng.randint(150, 400),
            sure_ms=self.rng.randint(600, 2500),
        )
