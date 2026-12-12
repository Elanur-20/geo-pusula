"""Wilson güven aralığı: elle hesaplanmış referans değerlerle doğrulama."""

import pytest

from geopusula.analyzer import analiz_et
from geopusula.config import Ayarlar, Marka
from geopusula.istatistik import wilson
from geopusula.providers.base import Cevap
from geopusula.report import _aralik


@pytest.mark.parametrize(
    "k, n, alt, ust",
    [
        (4, 30, 0.0531, 0.2968),
        (16, 30, 0.3614, 0.6977),
        (0, 30, 0.0, 0.1135),
        (30, 30, 0.8865, 1.0),
    ],
)
def test_wilson_elle_hesaplanan(k, n, alt, ust):
    a, u = wilson(k, n)
    assert a == pytest.approx(alt, abs=1e-3)
    assert u == pytest.approx(ust, abs=1e-3)


def test_wilson_uc_durumlar():
    assert wilson(0, 0) == (0.0, 0.0)
    assert wilson(0, 30)[0] == 0.0
    assert wilson(30, 30)[1] == 1.0
    with pytest.raises(ValueError):
        wilson(5, 3)


def test_aralik_metni():
    assert _aralik(0.0531, 0.2968) == "%5,3–29,7"


def test_analiz_araliklari_doldurur():
    ay = Ayarlar(proje="t", marka=Marka("Lescon"), rakipler=[Marka("Nike")], sorular=["s"], tekrar=30)
    kayitlar = [
        {"soru": "s", "tekrar_no": i + 1, "cevap": Cevap(metin="Lescon iyi" if i < 4 else "Nike iyi")}
        for i in range(30)
    ]
    a = analiz_et(ay, kayitlar)
    lescon = next(x for x in a.markalar if x.ad == "Lescon")
    assert lescon.gorunurluk == pytest.approx(4 / 30)
    assert (lescon.gorunurluk_alt, lescon.gorunurluk_ust) == pytest.approx((0.0531, 0.2968), abs=1e-3)
    assert lescon.ilk_sirada_alt == pytest.approx(0.0531, abs=1e-3)
