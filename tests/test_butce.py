"""Görev 2.2: --dry-run tahmini, bütçe sınırı ve başlangıç onayı."""

import sqlite3
from pathlib import Path

import pytest
import yaml

from geopusula import cli
from geopusula.config import Fiyat
from geopusula.cost import tahmin_et, tek_cevap_maliyeti
from geopusula.providers.base import Cevap


class SahteSaglayici:
    """Gerçek API yerine geçer; kaç kez oluşturulduğunu ve sorulduğunu sayar."""

    ad = "gemini"
    olusturma = 0
    soru_sayisi = 0

    def __init__(self, model, arama=False):
        type(self).olusturma += 1

    def sor(self, soru):
        type(self).soru_sayisi += 1
        return Cevap(metin="Lescon ve Nike önerilir.", girdi_token=1000, cikti_token=1000)


@pytest.fixture
def sahte(monkeypatch):
    SahteSaglayici.olusturma = SahteSaglayici.soru_sayisi = 0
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


def _olcumler(tmp_path: Path):
    db = tmp_path / "cikti" / "butce-testi" / "olcumler.db"
    con = sqlite3.connect(db)
    olcumler = con.execute("SELECT id, durum FROM olcum").fetchall()
    cevap = con.execute("SELECT COUNT(*) FROM cevap").fetchone()[0]
    con.close()
    return olcumler, cevap


# --- maliyet fonksiyonları ---


def test_tek_cevap_maliyeti_ilk_olcum_degerleri():
    # Ek B: 1.647 girdi + 8.733 çıktı token, 0,25 $ / 1,50 $ / 1M -> ≈ 0,0135 $
    c = Cevap(metin="", girdi_token=1647, cikti_token=8733)
    assert tek_cevap_maliyeti(c, Fiyat()) == pytest.approx(0.013512, abs=1e-6)
    c2 = Cevap(metin="", arama_sorgulari=["a", "b"])
    assert tek_cevap_maliyeti(c2, Fiyat()) == pytest.approx(2 / 1000 * 14.0)


def test_ucretsiz_kota_dusulur():
    f = Fiyat()  # 14 $ / 1000 arama, aylık 5000 ücretsiz
    t = tahmin_et(6000, 0, 0, 1.0, f, "test")
    assert t.arama_usd == pytest.approx(84.0)
    assert t.ucretsiz_kotayla_usd == pytest.approx(14.0)  # yalnız 1000 arama ücretli
    t2 = tahmin_et(100, 55, 300, 1.0, f, "test")
    assert t2.ucretsiz_kotayla_usd == pytest.approx(t2.token_usd)  # kota içinde: arama bedava


def test_tahmin_varsayilan_degerler():
    t = tahmin_et(30, 55, 300, 0.0, Fiyat(), "test")
    assert (t.girdi_token, t.cikti_token) == (1650, 9000)
    assert t.toplam_usd == pytest.approx(1650 / 1e6 * 0.25 + 9000 / 1e6 * 1.5)


# --- dry-run ---


def test_dry_run_saglayiciyi_hic_cagirmaz(sahte, config, tmp_path, capsys):
    cli.main(["olc", "-c", config(), "--dry-run"])
    assert sahte.olusturma == 0 and sahte.soru_sayisi == 0
    assert not (tmp_path / "cikti").exists()  # klasör ya da veritabanı da oluşturmaz
    cikti = capsys.readouterr().out
    assert "Sorgu sayısı" in cikti and ": 6 (3 soru × 2 tekrar)" in cikti
    assert "varsayılan" in cikti and "API çağrısı yapılmadı" in cikti


def test_dry_run_onceki_olcumu_kullanir(sahte, config, capsys):
    yol = config()
    cli.main(["olc", "-c", yol, "--evet"])  # 6 cevap, her biri 1000/1000 token
    capsys.readouterr()
    cli.main(["olc", "-c", yol, "--dry-run"])
    cikti = capsys.readouterr().out
    assert "önceki ölçüm (#1)" in cikti
    assert "6.000 girdi / 6.000 çıktı" in cikti


# --- bütçe sınırı ---


def test_butce_siniri_olcumu_durdurur_ve_kismi_kaydeder(sahte, config, tmp_path, capsys):
    # Her cevap 1000/1000 token = 0,00175 $. Sınır 0,005 $: 2 cevaptan sonra 3.'sü sınırı aşar.
    cli.main(["olc", "-c", config(), "--max-maliyet", "0.005"])
    assert sahte.soru_sayisi == 2
    olcumler, cevap = _olcumler(tmp_path)
    assert olcumler == [(1, "yarim")] and cevap == 2
    cikti = capsys.readouterr().out
    assert "Bütçe sınırına gelindi: 2/6 sorgu" in cikti and "0.0035 $" in cikti
    assert (tmp_path / "cikti" / "butce-testi" / "rapor.html").exists()  # kısmi rapor


def test_config_butcesi_ve_cli_onceligi(sahte, config, tmp_path):
    cli.main(["olc", "-c", config(max_maliyet_usd=0.004)])
    assert sahte.soru_sayisi == 2  # 0,0035 + 0,00175 > 0,004
    sahte.soru_sayisi = 0
    cli.main(["olc", "-c", config(max_maliyet_usd=0.004), "--max-maliyet", "1"])
    assert sahte.soru_sayisi == 6  # CLI değeri config'i ezer


def test_butce_yoksa_tamamlanir(sahte, config, tmp_path):
    cli.main(["olc", "-c", config()])
    assert sahte.soru_sayisi == 6
    assert _olcumler(tmp_path) == ([(1, "tamam")], 6)


def test_negatif_butce_reddedilir(config):
    with pytest.raises(SystemExit):
        cli.main(["olc", "-c", config(), "--max-maliyet", "0"])


# --- başlangıç onayı ---


def test_pahali_olcumde_onay_sorulur_hayir(sahte, config, monkeypatch, capsys):
    # 1M çıktı token tahmini -> 1,5 $ > 1 $
    yol = config(tahmini_cikti_token=1_000_000, tekrar=1, sorular=["Tek soru?"])
    monkeypatch.setattr("builtins.input", lambda _: "h")
    with pytest.raises(SystemExit) as e:
        cli.main(["olc", "-c", yol])
    assert "İptal" in str(e.value.code)
    assert sahte.olusturma == 0


def test_etkilesimsiz_ortamda_onay_hayir_sayilir(sahte, config, monkeypatch):
    yol = config(tahmini_cikti_token=1_000_000, tekrar=1, sorular=["Tek soru?"])

    def eof(_):
        raise EOFError

    monkeypatch.setattr("builtins.input", eof)
    with pytest.raises(SystemExit):
        cli.main(["olc", "-c", yol])
    assert sahte.olusturma == 0


def test_evet_bayragi_onayi_atlar(sahte, config, monkeypatch):
    yol = config(tahmini_cikti_token=1_000_000, tekrar=1, sorular=["Tek soru?"])
    monkeypatch.setattr("builtins.input", lambda _: pytest.fail("onay sorulmamalıydı"))
    cli.main(["olc", "-c", yol, "--evet"])
    assert sahte.soru_sayisi == 1


def test_ucuz_olcumde_onay_sorulmaz(sahte, config, monkeypatch):
    monkeypatch.setattr("builtins.input", lambda _: pytest.fail("onay sorulmamalıydı"))
    cli.main(["olc", "-c", config()])
    assert sahte.soru_sayisi == 6
