"""Görev 2.4: marka eşleştirme (Türkçe, takma ad, haric_tut, büyük harf duyarlılığı)."""

import pytest
import yaml

from geopusula.analyzer import analiz_et, gecis_konumlari, ilk_gecis
from geopusula.config import Ayarlar, Marka, YapilandirmaHatasi, yukle
from geopusula.providers.base import Cevap


@pytest.mark.parametrize("metin", ["NIKE önerilir", "Nike'ın modelleri", "nıke da var", "En iyisi: Nike.", "(Nike)"])
def test_nike_yazimlari_eslesir(metin):
    assert ilk_gecis(metin, Marka("Nike")) is not None


@pytest.mark.parametrize("metin", ["Nikeler pahalı", "Ernike marka", "nikemania"])
def test_kelime_icinde_eslesmez(metin):
    assert ilk_gecis(metin, Marka("Nike")) is None


def test_turkce_karakterli_marka_adi():
    m = Marka("Şık Adım")
    assert ilk_gecis("SIK ADIM mağazası", m) == 0
    assert ilk_gecis("şık adım'ın ürünleri", m) == 0


def test_takma_ad_ana_marka_sayilir():
    ay = Ayarlar(proje="t", marka=Marka("Lescon", takma_adlar=["Lescon Spor"]), rakipler=[Marka("Nike")], sorular=["s"])
    a = analiz_et(ay, [{"soru": "s", "tekrar_no": 1, "cevap": Cevap(metin="Lescon Spor mağazaları iyi.")}])
    assert next(x for x in a.markalar if x.ad == "Lescon").gecis_sayisi == 1


def test_takma_ad_tek_basina():
    assert ilk_gecis("En iyisi Kinetiks.", Marka("Kinetix", takma_adlar=["Kinetiks"])) is not None


def test_haric_tut_ifadesi_sayilmaz():
    puma = Marka("Puma", haric_tut=["puma hayvanı", "dağ puması"])
    assert ilk_gecis("Puma hayvanı çok hızlı koşar.", puma) is None
    assert ilk_gecis("Bir dağ puması gördüm.", puma) is None
    # Aynı metinde marka olarak da geçiyorsa o geçiş sayılır.
    metin = "Puma hayvanı hızlıdır; ayakkabı için Puma iyidir."
    assert ilk_gecis(metin, puma) == metin.index("Puma iyidir")


def test_buyuk_harf_duyarli():
    apple = Marka("Apple", buyuk_harf_duyarli=True)
    assert ilk_gecis("bir apple yedim", apple) is None
    assert ilk_gecis("Apple telefonları", apple) == 0
    assert ilk_gecis("APPLE ürünleri", apple) == 0
    # Varsayılan: duyarsız
    assert ilk_gecis("bir apple yedim", Marka("Apple")) is not None


def test_buyuk_harf_duyarli_turkce_harf():
    m = Marka("İz", buyuk_harf_duyarli=True)
    assert ilk_gecis("İz markası", m) == 0
    assert ilk_gecis("bir iz bıraktı", m) is None


def test_ayni_cevapta_iki_gecis_gorunurlukte_bir_sayilir():
    ay = Ayarlar(proje="t", marka=Marka("Lescon"), rakipler=[Marka("Nike")], sorular=["s"])
    kayitlar = [
        {"soru": "s", "tekrar_no": 1, "cevap": Cevap(metin="Lescon iyi. Lescon ucuz. LESCON!")},
        {"soru": "s", "tekrar_no": 2, "cevap": Cevap(metin="Nike iyi.")},
    ]
    a = analiz_et(ay, kayitlar)
    lescon = next(x for x in a.markalar if x.ad == "Lescon")
    assert lescon.gecis_sayisi == 1 and lescon.gorunurluk == 0.5


def test_konumlar_orijinal_metne_gore():
    metin = "İyi markalar: NIKE ve Nike'ın alt markası."
    konumlar = gecis_konumlari(metin, Marka("Nike"))
    assert [metin[a:b] for a, b in konumlar] == ["NIKE", "Nike"]


def test_config_haric_tut_ve_buyuk_harf_okunur(tmp_path):
    veri = {
        "proje": "t",
        "marka": {"ad": "Lescon"},
        "rakipler": [{"ad": "Puma", "haric_tut": ["puma hayvanı"], "buyuk_harf_duyarli": True}],
        "sorular": ["Koşu ayakkabısı?"],
    }
    yol = tmp_path / "c.yaml"
    yol.write_text(yaml.safe_dump(veri, allow_unicode=True), encoding="utf-8")
    puma = yukle(yol).rakipler[0]
    assert puma.haric_tut == ["puma hayvanı"] and puma.buyuk_harf_duyarli is True

    veri["rakipler"][0]["buyuk_harf_duyarli"] = "evet"
    yol.write_text(yaml.safe_dump(veri, allow_unicode=True), encoding="utf-8")
    with pytest.raises(YapilandirmaHatasi, match="true ya da false"):
        yukle(yol)
