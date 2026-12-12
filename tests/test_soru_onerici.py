"""Görev 4.4: soru önerici."""

import pytest
import yaml

from geopusula import cli
from geopusula.soru_onerici import KALIPLAR, soru_oner


def test_kategori_ek_almadan_yerlestirilir():
    s = soru_oner("koşu ayakkabısı", 5)
    assert len(s) == 5 and all("koşu ayakkabısı" in x.lower() for x in s)
    assert s[0] == "Koşu ayakkabısı için en iyi markalar hangileri?"  # cümle başı büyük harf
    assert len(set(s)) == 5


def test_sayi_kalip_sayisini_asamaz_ve_hatalar():
    assert len(soru_oner("kahve", 1000)) == len(KALIPLAR)
    with pytest.raises(ValueError):
        soru_oner("  ", 3)
    with pytest.raises(ValueError):
        soru_oner("kahve", 0)


def test_cli_yaml_ciktisi(capsys):
    cli.main(["sorular", "--kategori", "kahve makinesi", "--sayi", "4"])
    veri = yaml.safe_load(capsys.readouterr().out)
    assert len(veri["sorular"]) == 4 and all("kahve makinesi" in x.lower() for x in veri["sorular"])


def test_cli_config_ile_marka_uyarisi_ve_mevcut_sorular(config, capsys):
    yol = config(sorular=["Nike ayakkabı için en iyi markalar hangileri?"])
    cli.main(["sorular", "--kategori", "Nike ayakkabı", "--sayi", "3", "-c", yol])
    cikti = capsys.readouterr()
    veri = yaml.safe_load(cikti.out)
    assert len(veri["sorular"]) == 2  # config'teki soru çıkarıldı
    assert "marka adı içeriyor (Nike)" in cikti.err and "# UYARI:" in cikti.out


def test_cli_dosyaya_yazar_ustune_yazmaz(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    cli.main(["sorular", "--kategori", "çay", "--cikti", "s.yaml"])
    assert len(yaml.safe_load((tmp_path / "s.yaml").read_text(encoding="utf-8"))["sorular"]) == 20
    with pytest.raises(SystemExit):
        cli.main(["sorular", "--kategori", "çay", "--cikti", "s.yaml"])
