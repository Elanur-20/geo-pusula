"""Görev 2.5: rapor künyesi, vurgulama, analiz.json, erişilebilirlik ve baskı."""

import json
import re

from geopusula import __version__, cli
from geopusula.config import Ayarlar, Marka
from geopusula.report import vurgula
from geopusula.storage import Depo


def _ayar():
    return Ayarlar(
        proje="t",
        marka=Marka("Lescon", takma_adlar=["Lescon Spor"]),
        rakipler=[Marka("Nike"), Marka("Puma", haric_tut=["puma hayvanı"])],
        sorular=["s"],
    )


def test_vurgula_markalari_isaretler_ve_kendi_markasini_ayirir():
    h = vurgula("Önce NIKE, sonra Lescon'un ürünleri.", _ayar())
    assert '<mark title="Nike">NIKE</mark>' in h
    assert '<mark class="ben" title="Lescon">Lescon</mark>&#x27;un' in h


def test_vurgula_html_kacisi_yapar():
    h = vurgula("<script>alert(1)</script> Nike & Lescon", _ayar())
    assert "<script>" not in h and "&lt;script&gt;" in h and "&amp;" in h


def test_vurgula_takma_adi_tek_parca_isaretler():
    h = vurgula("Lescon Spor mağazası", _ayar())
    assert h.count("<mark") == 1 and ">Lescon Spor</mark>" in h


def test_vurgula_haric_tut_isaretlemez():
    h = vurgula("Puma hayvanı hızlıdır.", _ayar())
    assert "<mark" not in h


def test_rapor_kunye_json_ve_baski(sahte, config, tmp_path):
    cli.main(["olc", "-c", config()])
    klasor = tmp_path / "cikti" / "butce-testi"
    rapor = (klasor / "rapor.html").read_text(encoding="utf-8")

    # Künye: sağlayıcı, model, mod, tarih, soru × tekrar, toplam cevap, sürüm
    assert "Ölçüm künyesi" in rapor
    for beklenen in ("gemini", "gemini-3.1-flash-lite", "Arama kapalı", "3 × 2", __version__):
        assert beklenen in rapor
    # Örnek cevaplarda vurgu
    assert '<mark class="ben" title="Lescon">Lescon</mark>' in rapor
    # Isı haritası hücrelerinde yüzde metni var (yalnız renk değil)
    hucreler = re.findall(r"<td class='isi[^']*'[^>]*>([^<]*)</td>", rapor)
    assert hucreler and all(h.startswith("%") for h in hucreler)
    # Baskı stili
    assert "@media print" in rapor

    veri = json.loads((klasor / "analiz.json").read_text(encoding="utf-8"))
    assert veri["geo_pusula_surumu"] == __version__
    assert veri["olcum"]["durum"] == "tamam" and veri["olcum"]["beklenen_cevap"] == 6
    lescon = next(m for m in veri["markalar"] if m["ad"] == "Lescon")
    assert lescon["gorunurluk"] == 1.0
    assert 0 < lescon["gorunurluk_alt"] < 1 and lescon["gorunurluk_ust"] == 1.0
    assert veri["toplam_cevap"] == 6 and "maliyet_usd" in veri


def test_olcum_surumu_kaydedilir(sahte, config, tmp_path):
    cli.main(["olc", "-c", config()])
    depo = Depo(tmp_path / "cikti" / "butce-testi" / "olcumler.db")
    assert depo.son_olcum()["surum"] == __version__
    depo.kapat()
