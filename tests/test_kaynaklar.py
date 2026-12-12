"""Görev 4.3: kaynak (alıntı) analizi."""

import json

import pytest

from geopusula import cli
from geopusula.config import Ayarlar, Marka
from geopusula.kaynaklar import DIGER, MARKA_SITESI, RAKIP_SITESI, kaynak_analizi
from geopusula.providers.base import Cevap, Kaynak


def _ay(lescon_alan="lescon.com.tr"):
    return Ayarlar(
        proje="t",
        marka=Marka("Lescon", alan_adi=lescon_alan),
        rakipler=[Marka("Nike", alan_adi="nike.com"), Marka("Kinetix")],
        sorular=["S1?", "S2?"],
    )


def _k(soru, metin, *alanlar):
    kaynaklar = [Kaynak(baslik=a, url=f"https://{a}/x", alan_adi=a) for a in alanlar]
    return {"soru": soru, "tekrar_no": 1, "cevap": Cevap(metin=metin, kaynaklar=kaynaklar)}


KAYITLAR = [
    _k("S1?", "Lescon ve Nike.", "www.lescon.com.tr", "forum.com", "forum.com"),  # aynı site iki kez: bir sayılır
    _k("S1?", "Nike.", "nike.com", "forum.com"),
    _k("S2?", "Kinetix.", "magaza.lescon.com.tr", "haber.com.tr"),  # alt alan adı marka sitesidir
    _k("S2?", "Hiçbiri."),  # kaynaksız cevap
]


def test_site_turleri_ve_sayimlar():
    k = kaynak_analizi(_ay(), KAYITLAR)
    assert (k.toplam_cevap, k.kaynakli_cevap) == (4, 3)
    satir = {x.alan_adi: x for x in k.alanlar}
    assert [x.alan_adi for x in k.alanlar][0] == "forum.com" and satir["forum.com"].cevap_sayisi == 2
    assert satir["forum.com"].soru_sayisi == 1 and satir["forum.com"].oran == 0.5
    assert (satir["lescon.com.tr"].tur, satir["lescon.com.tr"].marka) == (MARKA_SITESI, "Lescon")
    assert satir["magaza.lescon.com.tr"].tur == MARKA_SITESI
    assert (satir["nike.com"].tur, satir["nike.com"].marka) == (RAKIP_SITESI, "Nike")
    assert satir["haber.com.tr"].tur == DIGER
    assert k.tur_dagilimi == {MARKA_SITESI: 2, RAKIP_SITESI: 1, DIGER: 3}


def test_marka_kaynaklari():
    k = kaynak_analizi(_ay(), KAYITLAR)
    m = {x.marka: x for x in k.marka_kaynaklari}
    # Lescon: sitesi 2 cevapta kaynak; adı 1 cevapta geçiyor ve o cevapta sitesi de kaynak.
    assert (m["Lescon"].cevap_sayisi, m["Lescon"].anildigi_cevap, m["Lescon"].anilip_kaynak) == (2, 1, 1)
    assert m["Lescon"].oran == 0.5
    assert (m["Nike"].cevap_sayisi, m["Nike"].anildigi_cevap, m["Nike"].anilip_kaynak) == (1, 2, 1)
    assert m["Kinetix"].alan_adi is None and m["Kinetix"].cevap_sayisi == 0


def test_icgoruler_marka_kaynak_gosterildi():
    g = kaynak_analizi(_ay(), KAYITLAR).icgoruler
    assert g[0] == "Kaynak gösterilen cevap: 3/4 (%75). Toplam 5 farklı site kaynak gösterildi."
    assert "Lescon sitesi (lescon.com.tr) 2 cevapta kaynak gösterildi (%50)" in g[1]
    assert "1 cevaptan 1 tanesinde" in g[1]
    assert g[2].startswith("En çok kaynak gösterilen site: forum.com (marka sitesi değil), 2 cevapta (%50)")
    assert "%50 kadarı marka siteleri dışından" in g[3] and "belirleyici" in g[3]


def test_icgoruler_marka_yok_rakip_var():
    kayitlar = [_k("S1?", "Nike.", "nike.com"), _k("S2?", "Nike.", "nike.com", "forum.com")]
    g = kaynak_analizi(_ay(), kayitlar).icgoruler
    assert "Lescon sitesi (lescon.com.tr) hiçbir cevapta kaynak gösterilmedi." in g[1]
    assert "rakip Nike sitesi (nike.com) 2 cevapta" in g[1]
    assert "(rakip Nike sitesi)" in g[2] and g[3].endswith("geliyor.")  # diğer siteler %33 < %50


def test_icgoruler_alan_adi_tanimsiz():
    g = kaynak_analizi(_ay(lescon_alan=None), KAYITLAR).icgoruler
    assert "'alan_adi' tanımlı değil" in g[1]


def test_icgoruler_hic_kaynak_yok():
    k = kaynak_analizi(_ay(), [_k("S1?", "Nike.")])
    assert k.alanlar == [] and k.icgoruler == [
        "Aramalı modda olmasına rağmen hiçbir cevapta kaynak dönmedi; kaynak analizi yapılamadı."
    ]
    assert kaynak_analizi(_ay(), []).icgoruler == []


# --- rapor ---


class _KaynakliSahte:
    def __init__(self, model, arama=False):
        self.arama = arama

    def sor(self, soru):
        alanlar = ["lescon.com.tr", "forum.com"] if self.arama else []
        return Cevap(
            metin="Lescon ve Nike.",
            kaynaklar=[Kaynak(baslik=a, url=f"https://{a}/", alan_adi=a) for a in alanlar],
            arama_sorgulari=[soru] if self.arama else [],
            girdi_token=10,
            cikti_token=10,
        )


@pytest.fixture
def kaynakli(monkeypatch, config):
    import geopusula.providers.gemini as gemini

    monkeypatch.setattr(gemini, "GeminiSaglayici", _KaynakliSahte)
    return config(marka={"ad": "Lescon", "alan_adi": "lescon.com.tr"})


def test_rapor_aramali_modda_kaynak_bolumu(kaynakli, tmp_path):
    cli.main(["olc", "-c", kaynakli, "--arama"])
    klasor = tmp_path / "cikti" / "butce-testi"
    rapor = (klasor / "rapor.html").read_text(encoding="utf-8")
    assert "Kaynak analizi" in rapor and "Site türüne göre" in rapor and "Markaların siteleri" in rapor
    assert "Lescon sitesi (lescon.com.tr) 6 cevapta kaynak gösterildi (%100)" in rapor
    satirlar = (klasor / "kaynak_alanlari.csv").read_text(encoding="utf-8-sig").splitlines()
    assert satirlar[0] == "alan_adi;tur;marka;cevap_sayisi;oran;soru_sayisi"
    assert "lescon.com.tr;marka_sitesi;Lescon;6;1.0000;3" in satirlar
    veri = json.loads((klasor / "analiz.json").read_text(encoding="utf-8"))
    assert veri["kaynak_analizi"]["kaynakli_cevap"] == 6


def test_rapor_model_bilgisi_modunda_not(kaynakli, tmp_path):
    cli.main(["olc", "-c", kaynakli])
    klasor = tmp_path / "cikti" / "butce-testi"
    rapor = (klasor / "rapor.html").read_text(encoding="utf-8")
    assert "Kaynak analizi" in rapor and "model bilgisi modunda (arama kapalı)" in rapor
    assert "Site türüne göre" not in rapor
    assert not (klasor / "kaynak_alanlari.csv").exists()
    assert json.loads((klasor / "analiz.json").read_text(encoding="utf-8"))["kaynak_analizi"] is None
