"""Görev 4.1: zaman içinde takip (trend)."""

import pytest
import yaml

from geopusula import cli
from geopusula.config import config_ozeti, yukle
from geopusula.istatistik import wilson
from geopusula.providers.base import Cevap
from geopusula.storage import Depo
from geopusula.trend import MarkaNoktasi, Seri, TrendNoktasi, degisimler, trend_hesapla


@pytest.fixture
def ayarlar(tmp_path):
    veri = {
        "proje": "Trend Testi",
        "marka": {"ad": "Lescon"},
        "rakipler": ["Nike"],
        "sorular": ["Soru bir?", "Soru iki?"],
        "tekrar": 5,
    }
    yol = tmp_path / "c.yaml"
    yol.write_text(yaml.safe_dump(veri, allow_unicode=True), encoding="utf-8")
    return yukle(yol)


def _olcum(depo, ayarlar, lescon_sayisi, *, model="m1", arama=False, ozet="hesapla", sorular=None, durum="tamam"):
    """10 cevaplık bir ölçüm ekler: ilk `lescon_sayisi` cevapta Lescon, hepsinde Nike geçer."""
    sorular = sorular or ayarlar.sorular
    oid = depo.olcum_baslat(
        "gemini", model, arama, False, proje=ayarlar.proje, config_ozet=config_ozeti(ayarlar) if ozet else None
    )
    i = 0
    for soru in sorular:
        for t in range(1, 6):
            metin = "Lescon ve Nike." if i < lescon_sayisi else "Nike."
            depo.cevap_ekle(oid, soru, t, Cevap(metin=metin))
            i += 1
    depo.durum_yaz(oid, durum)
    return oid


def test_uc_olcum_dogru_degerler(tmp_path, ayarlar):
    depo = Depo(tmp_path / "t.db")
    for k in (2, 5, 9):
        _olcum(depo, ayarlar, k)
    sonuc = trend_hesapla(ayarlar, depo)
    assert len(sonuc.seriler) == 1 and sonuc.haric_tutulan == 0 and sonuc.uyarilar == []
    noktalar = sonuc.seriler[0].noktalar
    assert [n.markalar["Lescon"].gorunurluk for n in noktalar] == [0.2, 0.5, 0.9]
    assert [n.markalar["Nike"].gorunurluk for n in noktalar] == [1.0, 1.0, 1.0]
    son = noktalar[-1].markalar["Lescon"]
    assert (son.alt, son.ust) == pytest.approx(wilson(9, 10))


def test_farkli_mod_ve_model_ayri_seri(tmp_path, ayarlar):
    depo = Depo(tmp_path / "t.db")
    _olcum(depo, ayarlar, 2)
    _olcum(depo, ayarlar, 3, arama=True)
    _olcum(depo, ayarlar, 4, model="m2")
    _olcum(depo, ayarlar, 5)
    sonuc = trend_hesapla(ayarlar, depo)
    anahtarlar = {s.anahtar: len(s.noktalar) for s in sonuc.seriler}
    assert anahtarlar == {("gemini", "m1", False): 2, ("gemini", "m1", True): 1, ("gemini", "m2", False): 1}
    assert any("ayrı seriler" in u for u in sonuc.uyarilar)


def test_yarim_ve_demo_olcumler_dahil_edilmez(tmp_path, ayarlar):
    depo = Depo(tmp_path / "t.db")
    _olcum(depo, ayarlar, 2)
    _olcum(depo, ayarlar, 5, durum="yarim")
    sonuc = trend_hesapla(ayarlar, depo)
    assert len(sonuc.seriler[0].noktalar) == 1


def test_soru_seti_degisince_haric_tumu_ile_gosterilir(tmp_path, ayarlar):
    depo = Depo(tmp_path / "t.db")
    eski = ayarlar.__class__(**{**ayarlar.__dict__, "sorular": ["Eski soru?", "Soru iki?"]})
    _olcum(depo, eski, 2)  # farklı soru setinin özetiyle
    _olcum(depo, ayarlar, 6)
    sonuc = trend_hesapla(ayarlar, depo)
    assert sonuc.haric_tutulan == 1 and len(sonuc.seriler[0].noktalar) == 1
    assert any("karşılaştırılamaz" in u for u in sonuc.uyarilar)

    tumu = trend_hesapla(ayarlar, depo, tum_olcumler=True)
    noktalar = tumu.seriler[0].noktalar
    assert len(noktalar) == 2 and [n.karsilastirilabilir for n in noktalar] == [False, True]


def test_ozetsiz_eski_olcum_soru_setiyle_eslesir(tmp_path, ayarlar):
    depo = Depo(tmp_path / "t.db")
    _olcum(depo, ayarlar, 3, ozet=None)  # aynı sorular, özet yok -> dahil
    _olcum(depo, ayarlar, 3, ozet=None, sorular=["Başka soru?", "Soru iki?"])  # farklı sorular -> hariç
    sonuc = trend_hesapla(ayarlar, depo)
    assert len(sonuc.seriler[0].noktalar) == 1 and sonuc.haric_tutulan == 1


def _seri(*degerler):
    noktalar = [
        TrendNoktasi(i, f"2026-12-1{i}T10:00:00", 30, {"A": MarkaNoktasi(v, a, u)})
        for i, (v, a, u) in enumerate(degerler)
    ]
    return Seri(("gemini", "m", False), noktalar)


def test_degisim_aralik_cakisiyorsa_anlamli_degil():
    d = degisimler(_seri((0.13, 0.05, 0.30), (0.20, 0.10, 0.37)))[0]
    assert d.fark == pytest.approx(0.07) and d.anlamli is False


def test_degisim_aralik_cakismiyorsa_anlamli():
    d = degisimler(_seri((0.10, 0.03, 0.25), (0.60, 0.42, 0.75)))[0]
    assert d.fark == pytest.approx(0.50) and d.anlamli is True


def test_tek_olcumde_degisim_yok():
    assert degisimler(_seri((0.1, 0.0, 0.3))) == []


def test_cli_trend_html_ve_csv(sahte, config, tmp_path, capsys):
    yol = config()
    cli.main(["olc", "-c", yol])
    cli.main(["olc", "-c", yol])
    capsys.readouterr()
    cli.main(["trend", "-c", yol])
    klasor = tmp_path / "cikti" / "butce-testi"
    html = (klasor / "trend.html").read_text(encoding="utf-8")
    assert "<polyline" in html and "Değişim" in html and "anlamlı değil" in html
    assert "%95 GA" in html  # nokta ipuçları
    satirlar = (klasor / "trend.csv").read_text(encoding="utf-8-sig").splitlines()
    assert len(satirlar) == 1 + 2 * 2  # başlık + 2 ölçüm × 2 marka
    assert "2 ölçüm, 1 seri" in capsys.readouterr().out


def test_cli_trend_olcum_yoksa(config):
    with pytest.raises(SystemExit) as e:
        cli.main(["trend", "-c", config()])
    assert "kayıtlı ölçüm yok" in str(e.value.code)
