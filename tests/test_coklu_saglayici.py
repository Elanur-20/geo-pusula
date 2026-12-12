"""Görev 4.2: birden çok sağlayıcıyla ölçüm (yapılandırma, ölçüm, devam, rapor, trend)."""

import json
import sqlite3

import pytest
import yaml

from geopusula import cli
from geopusula.config import YapilandirmaHatasi, yukle
from geopusula.providers.base import Cevap
from geopusula.storage import Depo


def _yaml(tmp_path, **veri):
    temel = {"proje": "P", "marka": "Lescon", "rakipler": ["Nike"], "sorular": ["Soru?"]}
    yol = tmp_path / "c.yaml"
    yol.write_text(yaml.safe_dump({**temel, **veri}, allow_unicode=True), encoding="utf-8")
    return yol


# --- yapılandırma ---


def test_eski_yapilandirma_tek_gemini_olur(tmp_path):
    ay = yukle(_yaml(tmp_path, model="gemini-x", fiyat={"girdi_1m_token": 9}))
    assert [(s.ad, s.model) for s in ay.saglayicilar] == [("gemini", "gemini-x")]
    assert ay.saglayicilar[0].fiyat.girdi_1m_token == 9 and ay.saglayicilar[0].fiyat.cikti_1m_token == 1.5
    assert ay.model == "gemini-x" and ay.fiyat is ay.saglayicilar[0].fiyat


def test_saglayici_listesi(tmp_path):
    ay = yukle(
        _yaml(
            tmp_path,
            saglayicilar=["gemini", {"ad": "OpenAI", "model": "gpt-x", "fiyat": {"arama_1000_sorgu": 25}}, "anthropic"],
        )
    )
    assert [(s.ad, s.model) for s in ay.saglayicilar] == [
        ("gemini", "gemini-3.1-flash-lite"),
        ("openai", "gpt-x"),
        ("anthropic", "claude-opus-5-5"),
    ]
    openai = ay.fiyat_bul("openai")
    assert (openai.girdi_1m_token, openai.arama_1000_sorgu, openai.aylik_ucretsiz_arama) == (0.10, 25.0, 0)
    assert ay.fiyat_bul("perplexity").arama_1000_sorgu == 2.5  # listede yok: varsayılan


@pytest.mark.parametrize(
    ("veri", "alan"),
    [
        ({"saglayicilar": ["bard"]}, "saglayicilar[0].ad"),
        ({"saglayicilar": ["openai", "openai"]}, "saglayicilar[1]"),
        ({"saglayicilar": []}, "saglayicilar"),
        ({"saglayicilar": [{"ad": "openai", "sicaklik": 1}]}, "saglayicilar[0]"),
        ({"saglayicilar": [{"ad": "openai", "fiyat": {"kur": 1}}]}, "saglayicilar[0].fiyat"),
        ({"saglayicilar": ["openai"], "model": "x"}, "model"),
        ({"saglayicilar": ["openai"], "fiyat": {}}, "fiyat"),
    ],
)
def test_hatali_saglayici_yapilandirmasi(tmp_path, veri, alan):
    with pytest.raises(YapilandirmaHatasi) as e:
        yukle(_yaml(tmp_path, **veri))
    assert e.value.alan == alan


# --- uçtan uca (sahte sağlayıcılarla) ---


class _Sahte:
    metin = ""
    sayac: dict = {}
    kes_sonra: int | None = None

    def __init__(self, model, arama=False):
        self.model = model

    def sor(self, soru):
        toplam = sum(_Sahte.sayac.values())
        if _Sahte.kes_sonra is not None and toplam >= _Sahte.kes_sonra:
            raise KeyboardInterrupt
        _Sahte.sayac[self.ad] = _Sahte.sayac.get(self.ad, 0) + 1
        return Cevap(metin=self.metin, girdi_token=1000, cikti_token=1000)


class _SahteGemini(_Sahte):
    ad, metin = "gemini", "Lescon ve Nike önerilir."


class _SahteOpenAI(_Sahte):
    ad, metin = "openai", "Nike önerilir."


@pytest.fixture
def iki_saglayici(monkeypatch, config):
    import geopusula.providers.gemini as gemini
    import geopusula.providers.openai_saglayici as openai_saglayici

    _Sahte.sayac, _Sahte.kes_sonra = {}, None
    monkeypatch.setattr(gemini, "GeminiSaglayici", _SahteGemini)
    monkeypatch.setattr(openai_saglayici, "OpenAISaglayici", _SahteOpenAI)
    return config(saglayicilar=["gemini", "openai"])


def _cevaplar(tmp_path):
    db = sqlite3.connect(tmp_path / "cikti" / "butce-testi" / "olcumler.db")
    try:
        return db.execute("SELECT saglayici, model, soru, tekrar_no FROM cevap ORDER BY id").fetchall()
    finally:
        db.close()


def test_iki_saglayiciyla_olcum_ve_rapor(iki_saglayici, tmp_path, capsys):
    cli.main(["olc", "-c", iki_saglayici])
    satirlar = _cevaplar(tmp_path)
    assert len(satirlar) == 12 and _Sahte.sayac == {"gemini": 6, "openai": 6}
    assert {(s, m) for s, m, _, _ in satirlar} == {("gemini", "gemini-3.1-flash-lite"), ("openai", "gpt-6-luna")}
    assert len(set(satirlar)) == 12  # her (sağlayıcı, soru, tekrar) bir kez

    klasor = tmp_path / "cikti" / "butce-testi"
    rapor = (klasor / "rapor.html").read_text(encoding="utf-8")
    assert "Sağlayıcılara göre görünürlük" in rapor and "Sağlayıcılara göre maliyet" in rapor
    assert "Lescon · gemini: %100,0" in rapor and "Lescon · openai: %0,0" in rapor

    veri = json.loads((klasor / "analiz.json").read_text(encoding="utf-8"))
    assert veri["olcum"]["saglayici"] == "gemini+openai"
    lescon = {p["ad"]: next(m for m in p["markalar"] if m["ad"] == "Lescon") for p in veri["saglayicilar"]}
    assert lescon["gemini"]["gorunurluk"] == 1.0 and lescon["openai"]["gorunurluk"] == 0.0
    assert next(m for m in veri["markalar"] if m["ad"] == "Lescon")["gorunurluk"] == 0.5
    # Maliyet sağlayıcı başına kendi fiyatıyla: gemini 6×(0,25+1,5)/1000, openai 6×(0,10+0,50)/1000
    maliyet = {p["ad"]: p["maliyet_usd"]["toplam_usd"] for p in veri["saglayicilar"]}
    assert maliyet["gemini"] == pytest.approx(0.0105) and maliyet["openai"] == pytest.approx(0.0036)
    assert veri["maliyet_usd"]["toplam_usd"] == pytest.approx(0.0141)
    assert (klasor / "saglayici_ozeti.csv").exists()


def test_tek_saglayici_secimi(iki_saglayici, tmp_path):
    cli.main(["olc", "-c", iki_saglayici, "--saglayici", "openai"])
    assert _Sahte.sayac == {"openai": 6}
    db = Depo(tmp_path / "cikti" / "butce-testi" / "olcumler.db")
    assert db.son_olcum()["saglayici"] == "openai"
    db.kapat()


def test_model_birden_cok_saglayiciyla_kullanilamaz(iki_saglayici, capsys):
    with pytest.raises(SystemExit):
        cli.main(["olc", "-c", iki_saglayici, "--model", "x"])
    assert "--saglayici" in capsys.readouterr().err


def test_coklu_devam(iki_saglayici, tmp_path):
    _Sahte.kes_sonra = 5
    with pytest.raises(SystemExit):
        cli.main(["olc", "-c", iki_saglayici])
    assert len(_cevaplar(tmp_path)) == 5
    _Sahte.kes_sonra = None
    cli.main(["olc", "-c", iki_saglayici, "--devam"])
    satirlar = _cevaplar(tmp_path)
    assert len(satirlar) == 12 and len(set(satirlar)) == 12


def test_coklu_dry_run(iki_saglayici, capsys):
    cli.main(["olc", "-c", iki_saglayici, "--dry-run"])
    cikti = capsys.readouterr().out
    assert ": 12 (3 soru × 2 tekrar × 2 sağlayıcı)" in cikti and "Sağlayıcılara göre" in cikti
    assert "gpt-6-luna" in cikti and _Sahte.sayac == {}


def test_coklu_trend_ayri_seriler(iki_saglayici, tmp_path, capsys):
    cli.main(["olc", "-c", iki_saglayici])
    cli.main(["trend", "-c", iki_saglayici])
    assert "(2 ölçüm, 2 seri)" in capsys.readouterr().out  # bir ölçüm, iki sağlayıcı serisi
    from geopusula.trend import trend_hesapla

    depo = Depo(tmp_path / "cikti" / "butce-testi" / "olcumler.db")
    sonuc = trend_hesapla(yukle(iki_saglayici), depo)
    depo.kapat()
    assert {s.anahtar[:2] for s in sonuc.seriler} == {("gemini", "gemini-3.1-flash-lite"), ("openai", "gpt-6-luna")}


def test_coklu_demo(config, tmp_path):
    cli.main(["demo", "-c", config(saglayicilar=["gemini", "anthropic"])])
    rapor = (tmp_path / "cikti" / "butce-testi-demo" / "rapor.html").read_text(encoding="utf-8")
    assert "Sağlayıcılara göre görünürlük" in rapor and "DEMO" in rapor


def test_eski_veritabaninda_cevap_saglayicisi_olcumden_gelir(tmp_path):
    yol = tmp_path / "eski.db"
    db = sqlite3.connect(yol)
    db.executescript(
        """CREATE TABLE olcum (id INTEGER PRIMARY KEY AUTOINCREMENT, baslangic TEXT NOT NULL, saglayici TEXT NOT NULL,
        model TEXT NOT NULL, arama INTEGER NOT NULL, demo INTEGER NOT NULL DEFAULT 0);
        CREATE TABLE cevap (id INTEGER PRIMARY KEY AUTOINCREMENT, olcum_id INTEGER NOT NULL, soru TEXT NOT NULL,
        tekrar_no INTEGER NOT NULL, metin TEXT NOT NULL, kaynaklar TEXT NOT NULL, sorgular TEXT NOT NULL,
        girdi_token INTEGER NOT NULL, cikti_token INTEGER NOT NULL, sure_ms INTEGER NOT NULL, zaman TEXT NOT NULL);
        INSERT INTO olcum VALUES (1, '2026-12-10T10:00:00', 'gemini', 'gemini-eski', 1, 0);
        INSERT INTO cevap VALUES (1, 1, 'S?', 1, 'Nike', '[]', '["q1","q2"]', 50, 300, 900, '2026-12-10T10:00:01');"""
    )
    db.commit()
    db.close()
    depo = Depo(yol)
    k = depo.cevaplar(1)[0]
    assert (k["saglayici"], k["model"], k["cevap"].faturali_arama) == ("gemini", "gemini-eski", 2)
    assert depo.cevaplanan(1) == {("gemini", "S?", 1)}
    assert depo.ortalama_kullanim("gemini-eski", True) == (1, 50.0, 300.0, 2.0)
    depo.kapat()
