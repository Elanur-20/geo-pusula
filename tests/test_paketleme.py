"""Paketleme: sürüm, paket içi örnek config ve .env yükleme sırası."""

import os
from pathlib import Path

import pytest

from geopusula import __version__, cli

KOK = Path(__file__).resolve().parent.parent


def test_surum(capsys):
    with pytest.raises(SystemExit) as e:
        cli.main(["--version"])
    assert e.value.code == 0
    assert capsys.readouterr().out.strip() == f"GEO Pusula {__version__}"


def test_paket_ici_ornek_repo_ornegiyle_ayni():
    paket = KOK / "geopusula" / "ornekler" / cli.ORNEK_CONFIG
    repo = KOK / "config" / cli.ORNEK_CONFIG
    assert paket.read_bytes() == repo.read_bytes(), "İki örnek config birbirinden ayrılmış; ikisini eşitleyin."


def test_paket_ici_ornek_okunur():
    a = cli._ornek_config_yukle()
    assert a.marka.ad == "Lescon" and len(a.sorular) == 10


def test_env_once_calisma_dizini_ve_tanimli_degisken_ezilmez(tmp_path, monkeypatch):
    cwd_env = tmp_path / "cwd.env"
    kok_env = tmp_path / "kok.env"
    cwd_env.write_text("GP_TEST_A=cwd\nGP_TEST_B=cwd\n", encoding="utf-8")
    kok_env.write_text("GP_TEST_A=kok\nGP_TEST_C=kok\n# yorum\n", encoding="utf-8")
    monkeypatch.setenv("GP_TEST_B", "ortam")
    monkeypatch.delenv("GP_TEST_A", raising=False)
    monkeypatch.delenv("GP_TEST_C", raising=False)

    cli._env_yukle([cwd_env, kok_env])

    assert os.environ["GP_TEST_A"] == "cwd"  # çalışma dizini önce gelir
    assert os.environ["GP_TEST_B"] == "ortam"  # tanımlı değişken ezilmez
    assert os.environ["GP_TEST_C"] == "kok"  # yalnız kökte olan da okunur
    for k in ("GP_TEST_A", "GP_TEST_C"):
        monkeypatch.delenv(k, raising=False)


def test_env_dosyalari_sirasi(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    yollar = cli._env_dosyalari()
    assert yollar[0] == tmp_path / ".env"
    assert yollar[-1] == cli.KOK / ".env"
