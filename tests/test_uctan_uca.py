"""Demo sağlayıcıyla ölçüm → veritabanı → rapor akışını uçtan uca test eder."""

from pathlib import Path

from geopusula import cli
from geopusula.config import yukle

ORNEK = Path(__file__).resolve().parent.parent / "config" / "ornek_spor_ayakkabi.yaml"


def test_demo_rapor_uretir(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    cli.main(["demo", "-c", str(ORNEK)])
    klasor = tmp_path / "cikti" / "spor-ayakkabi-ornegi-demo"
    rapor = (klasor / "rapor.html").read_text(encoding="utf-8")
    assert "DEMO VERİSİ" in rapor
    assert (klasor / "marka_ozeti.csv").exists() and (klasor / "soru_matrisi.csv").exists()


def test_demo_config_verilmeden_calisir(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    cli.main(["demo"])
    assert (tmp_path / "cikti" / "spor-ayakkabi-ornegi-demo" / "rapor.html").exists()


def test_ornek_yapilandirma_gecerli():
    a = yukle(ORNEK)
    assert a.marka.ad == "Lescon" and len(a.sorular) == 10 and a.tekrar == 3
