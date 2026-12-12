import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import pytest  # noqa: E402
import yaml  # noqa: E402

from geopusula.providers.base import Cevap  # noqa: E402


class SahteSaglayici:
    """Gerçek API yerine geçer; kaç kez oluşturulduğunu ve sorulduğunu sayar."""

    ad = "gemini"
    olusturma = 0
    soru_sayisi = 0
    kes_sonra: int | None = None  # bu kadar cevaptan sonra Ctrl+C (KeyboardInterrupt) taklit edilir
    hata_sonra: int | None = None  # bu kadar cevaptan sonra API hatası taklit edilir

    def __init__(self, model, arama=False):
        type(self).olusturma += 1

    def sor(self, soru):
        if self.kes_sonra is not None and self.soru_sayisi >= self.kes_sonra:
            raise KeyboardInterrupt
        if self.hata_sonra is not None and self.soru_sayisi >= self.hata_sonra:
            raise RuntimeError("API 503: kota doldu")
        type(self).soru_sayisi += 1
        return Cevap(metin="Lescon ve Nike önerilir.", girdi_token=1000, cikti_token=1000)


@pytest.fixture
def sahte(monkeypatch):
    SahteSaglayici.olusturma = SahteSaglayici.soru_sayisi = 0
    SahteSaglayici.kes_sonra = SahteSaglayici.hata_sonra = None
    import geopusula.providers.gemini as gemini

    monkeypatch.setattr(gemini, "GeminiSaglayici", SahteSaglayici)
    return SahteSaglayici


@pytest.fixture
def config(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)

    def yaz(**ek):
        veri = {
            "proje": "Bütçe Testi",
            "marka": {"ad": "Lescon"},
            "rakipler": ["Nike"],
            "sorular": ["Soru bir?", "Soru iki?", "Soru üç?"],
            "tekrar": 2,
            "bekleme_saniye": 0,
            **ek,
        }
        yol = tmp_path / "c.yaml"
        yol.write_text(yaml.safe_dump(veri, allow_unicode=True), encoding="utf-8")
        return str(yol)

    return yaz
