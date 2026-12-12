"""Yapılandırma doğrulaması ve `geo-pusula init` şablonu."""

from pathlib import Path

import pytest
import yaml

from geopusula import cli
from geopusula.config import YapilandirmaHatasi, yukle
from geopusula.sablon import sablon_yaz

GECERLI = """
proje: Test
marka: {ad: Lescon, takma_adlar: [Lescon Spor]}
rakipler: [{ad: Nike}, Adidas]
sorular:
  - Uygun fiyatlı spor ayakkabı markaları hangileri?
tekrar: 2
"""


def _yaz(tmp_path: Path, metin: str) -> Path:
    yol = tmp_path / "c.yaml"
    yol.write_text(metin, encoding="utf-8")
    return yol


def _gecerli(**degisiklik) -> str:
    veri = yaml.safe_load(GECERLI)
    for k, v in degisiklik.items():
        if v is None:
            veri.pop(k, None)
        else:
            veri[k] = v
    return yaml.safe_dump(veri, allow_unicode=True)


# --- init şablonu ---


def test_sablon_yaml_olarak_okunur_ve_gecerli(tmp_path):
    yol = sablon_yaz(tmp_path / "markam.yaml")
    veri = yaml.safe_load(yol.read_text(encoding="utf-8"))
    for alan in ("proje", "marka", "rakipler", "sorular", "saglayicilar", "tekrar", "arama"):
        assert alan in veri
    a = yukle(yol)
    assert a.marka.ad == "Markam" and len(a.rakipler) >= 1 and a.sorular
    assert [s.ad for s in a.saglayicilar] == ["gemini"] and a.saglayicilar[0].fiyat.aylik_ucretsiz_arama == 5000
    assert a.uyarilar == []  # şablondaki sorular marka adı içermemeli


def test_sablon_yorum_satirlari_icerir(tmp_path):
    metin = sablon_yaz(tmp_path / "m.yaml").read_text(encoding="utf-8")
    assert metin.count("#") >= 15


def test_init_var_olan_dosyanin_uzerine_yazmaz(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    (tmp_path / "markam.yaml").write_text("eski", encoding="utf-8")
    with pytest.raises(SystemExit) as e:
        cli.main(["init", "markam.yaml"])
    assert "--zorla" in str(e.value.code)
    assert (tmp_path / "markam.yaml").read_text(encoding="utf-8") == "eski"

    cli.main(["init", "markam.yaml", "--zorla"])
    assert "proje:" in (tmp_path / "markam.yaml").read_text(encoding="utf-8")


def test_init_varsayilan_dosya_adi(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    cli.main(["init"])
    assert (tmp_path / "markam.yaml").exists()


# --- doğrulama ---


@pytest.mark.parametrize("alan", ["proje", "marka", "sorular", "rakipler"])
def test_eksik_alan_anlasilir_hata(tmp_path, alan):
    with pytest.raises(YapilandirmaHatasi) as e:
        yukle(_yaz(tmp_path, _gecerli(**{alan: None})))
    assert e.value.alan == alan
    assert f"'{alan}'" in str(e.value)


def test_bos_soru_listesi_hata(tmp_path):
    with pytest.raises(YapilandirmaHatasi, match="en az bir soru"):
        yukle(_yaz(tmp_path, _gecerli(sorular=["  "])))


def test_bos_rakip_listesi_hata(tmp_path):
    with pytest.raises(YapilandirmaHatasi, match="en az bir rakip"):
        yukle(_yaz(tmp_path, _gecerli(rakipler=[])))


@pytest.mark.parametrize("deger", [0, -1])
def test_tekrar_en_az_bir(tmp_path, deger):
    with pytest.raises(YapilandirmaHatasi, match="en az 1"):
        yukle(_yaz(tmp_path, _gecerli(tekrar=deger)))


def test_tekrar_sayi_degilse_anlasilir_hata(tmp_path):
    with pytest.raises(YapilandirmaHatasi, match="tam sayı bekleniyordu"):
        yukle(_yaz(tmp_path, _gecerli(tekrar="üç")))


def test_ayni_marka_iki_kez_hata(tmp_path):
    with pytest.raises(YapilandirmaHatasi, match="her marka adı bir kez"):
        yukle(_yaz(tmp_path, _gecerli(rakipler=["Nike", "NIKE"])))


def test_takma_ad_baska_markayla_cakisirsa_hata(tmp_path):
    with pytest.raises(YapilandirmaHatasi, match="nike"):
        yukle(_yaz(tmp_path, _gecerli(rakipler=["Nike", {"ad": "Adidas", "takma_adlar": ["Nike"]}])))


def test_markada_ad_eksik_hata(tmp_path):
    with pytest.raises(YapilandirmaHatasi) as e:
        yukle(_yaz(tmp_path, _gecerli(rakipler=[{"alan_adi": "x.com"}])))
    assert e.value.alan == "rakipler[0].ad"


def test_bilinmeyen_fiyat_alani_hata(tmp_path):
    with pytest.raises(YapilandirmaHatasi, match="bilinmeyen alan: girdi_fiyat"):
        yukle(_yaz(tmp_path, _gecerli(fiyat={"girdi_fiyat": 1})))


def test_bozuk_yaml_anlasilir_hata(tmp_path):
    with pytest.raises(YapilandirmaHatasi, match="YAML okunamadı"):
        yukle(_yaz(tmp_path, "proje: [kapanmayan"))


def test_marka_adi_iceren_soru_uyari_verir(tmp_path):
    a = yukle(_yaz(tmp_path, _gecerli(sorular=["Nike'ın koşu ayakkabıları iyi mi?", "En iyi koşu ayakkabısı?"])))
    assert len(a.uyarilar) == 1
    assert "marka adı içeriyor" in a.uyarilar[0] and "Nike" in a.uyarilar[0]


def test_takma_ad_iceren_soru_da_uyari_verir(tmp_path):
    a = yukle(_yaz(tmp_path, _gecerli(sorular=["Lescon Spor mağazaları nerede?"])))
    assert a.uyarilar and "Lescon" in a.uyarilar[0]


def test_cli_hata_mesaji_ve_uyari(tmp_path, monkeypatch, capsys):
    monkeypatch.chdir(tmp_path)
    with pytest.raises(SystemExit) as e:
        cli.main(["demo", "-c", str(_yaz(tmp_path, _gecerli(rakipler=[])))])
    assert "Yapılandırma hatası" in str(e.value.code) and "rakipler" in str(e.value.code)

    cli.main(["demo", "-c", str(_yaz(tmp_path, _gecerli(sorular=["Adidas mı Nike mı?"])))])
    assert "marka adı içeriyor" in capsys.readouterr().err
