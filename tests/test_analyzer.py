from geopusula.analyzer import analiz_et, ilk_gecis, normallestir, siralama
from geopusula.config import Ayarlar, Marka
from geopusula.providers.base import Cevap, Kaynak


def _ayar():
    return Ayarlar(
        proje="t",
        marka=Marka("Lescon", alan_adi="lescon.com.tr"),
        rakipler=[Marka("Nike"), Marka("Kinetix", takma_adlar=["Kinetiks"])],
        sorular=["s1", "s2"],
        tekrar=2,
    )


def test_normallestir_turkce():
    assert normallestir("NIKE") == "nike"
    assert normallestir("İSTANBUL Işık Şeker Çay Öz Ünlü Ğ") == "istanbul isik seker cay oz unlu g"


def test_ek_almis_marka_eslesir_ama_kelime_icinde_eslesmez():
    m = Marka("Nike")
    assert ilk_gecis("Nike'ın modelleri iyi", m) == 0
    assert ilk_gecis("NIKE önerilir", m) == 0
    assert ilk_gecis("Nikeler", m) is None
    assert ilk_gecis("Ernike marka", m) is None


def test_takma_ad():
    assert ilk_gecis("Kinetiks uygun", Marka("Kinetix", takma_adlar=["Kinetiks"])) == 0


def test_siralama_ilk_gecise_gore():
    a = _ayar()
    s = siralama("Önce Nike, sonra Lescon ve en son Kinetix. Nike tekrar.", a.tum_markalar)
    assert s == {"Nike": 1, "Lescon": 2, "Kinetix": 3}


def test_analiz_metrikleri():
    a = _ayar()
    kayit = [
        {
            "soru": "s1",
            "cevap": Cevap(
                "Lescon ve Nike", kaynaklar=[Kaynak("lescon.com.tr", "u", "lescon.com.tr")], arama_sorgulari=["q"]
            ),
        },
        {"soru": "s1", "cevap": Cevap("Nike")},
        {"soru": "s2", "cevap": Cevap("Kinetix, Lescon")},
        {"soru": "s2", "cevap": Cevap("marka yok")},
    ]
    r = analiz_et(a, kayit)
    m = {x.ad: x for x in r.markalar}
    assert r.toplam_cevap == 4 and r.hic_marka_yok == 1
    assert m["Lescon"].gorunurluk == 0.5
    assert m["Nike"].gorunurluk == 0.5
    assert m["Lescon"].ortalama_sira == 1.5
    assert m["Lescon"].ilk_sirada == 0.25
    assert abs(sum(x.ses_payi for x in r.markalar) - 1) < 1e-9
    assert m["Lescon"].kaynak_gosterilme == 1
    assert r.soru_matrisi["s1"]["Nike"] == 1.0
    assert r.arama_sorgusu == 1
