"""Görev 2.3: şema migrasyonu, yarım ölçüm ve --devam."""

import sqlite3
from collections import Counter

import pytest

from geopusula import cli
from geopusula.config import config_ozeti, yukle
from geopusula.storage import Depo

ESKI_SEMA = """
CREATE TABLE olcum (
    id INTEGER PRIMARY KEY AUTOINCREMENT, baslangic TEXT NOT NULL, saglayici TEXT NOT NULL,
    model TEXT NOT NULL, arama INTEGER NOT NULL, demo INTEGER NOT NULL DEFAULT 0
);
CREATE TABLE cevap (
    id INTEGER PRIMARY KEY AUTOINCREMENT, olcum_id INTEGER NOT NULL REFERENCES olcum(id),
    soru TEXT NOT NULL, tekrar_no INTEGER NOT NULL, metin TEXT NOT NULL, kaynaklar TEXT NOT NULL,
    sorgular TEXT NOT NULL, girdi_token INTEGER NOT NULL, cikti_token INTEGER NOT NULL,
    sure_ms INTEGER NOT NULL, zaman TEXT NOT NULL
);
INSERT INTO olcum (baslangic, saglayici, model, arama, demo)
    VALUES ('2026-12-10T21:48:00', 'gemini', 'gemini-3.1-flash-lite', 0, 0);
INSERT INTO cevap (olcum_id, soru, tekrar_no, metin, kaynaklar, sorgular, girdi_token, cikti_token, sure_ms, zaman)
    VALUES (1, 'Soru bir?', 1, 'Lescon iyi.', '[]', '[]', 55, 291, 15000, '2026-12-10T21:48:10');
"""


def _db(tmp_path):
    return tmp_path / "cikti" / "butce-testi" / "olcumler.db"


def _durumlar(tmp_path):
    con = sqlite3.connect(_db(tmp_path))
    olcumler = con.execute("SELECT id, durum FROM olcum ORDER BY id").fetchall()
    ciftler = Counter(con.execute("SELECT olcum_id, soru, tekrar_no FROM cevap").fetchall())
    con.close()
    return olcumler, ciftler


def test_eski_sema_migrasyonla_acilir(tmp_path):
    yol = tmp_path / "eski.db"
    con = sqlite3.connect(yol)
    con.executescript(ESKI_SEMA)
    con.close()

    depo = Depo(yol)
    olcum = depo.son_olcum()
    assert olcum["durum"] == "tamam"  # eski ölçümler tamam sayılır
    assert olcum["proje"] is None and olcum["config_ozet"] is None
    assert len(depo.cevaplar(1)) == 1
    depo.kapat()
    Depo(yol).kapat()  # ikinci açılışta migrasyon tekrar sorun çıkarmaz


def test_eski_veritabanindan_rapor_uretilir(tmp_path, monkeypatch, config):
    yol = config()
    db = _db(tmp_path)
    db.parent.mkdir(parents=True)
    con = sqlite3.connect(db)
    con.executescript(ESKI_SEMA)
    con.close()
    cli.main(["rapor", "-c", yol])
    rapor = (db.parent / "rapor.html").read_text(encoding="utf-8")
    assert "tamamlanmadı" not in rapor


def test_config_ozeti_soru_ve_markalara_bagli(tmp_path, config):
    a = yukle(config())
    b = yukle(config(tekrar=5, model="baska-model"))  # tekrar ve model özete girmez
    c = yukle(config(sorular=["Farklı soru?"]))
    d = yukle(config(rakipler=["Adidas"]))
    assert config_ozeti(a) == config_ozeti(b)
    assert config_ozeti(a) != config_ozeti(c)
    assert config_ozeti(a) != config_ozeti(d)


def test_olcum_proje_ve_ozet_kaydeder(sahte, tmp_path, config):
    yol = config()
    cli.main(["olc", "-c", yol])
    depo = Depo(_db(tmp_path))
    o = depo.son_olcum()
    depo.kapat()
    assert o["proje"] == "Bütçe Testi" and o["config_ozet"] == config_ozeti(yukle(yol)) and o["durum"] == "tamam"


def test_ctrl_c_yarim_birakir_devam_tamamlar_tekrar_yok(sahte, tmp_path, config, capsys):
    yol = config()  # 3 soru × 2 tekrar = 6
    sahte.kes_sonra = 4
    with pytest.raises(SystemExit) as e:
        cli.main(["olc", "-c", yol])
    assert "--devam" in str(e.value.code)
    olcumler, ciftler = _durumlar(tmp_path)
    assert olcumler == [(1, "yarim")] and sum(ciftler.values()) == 4

    sahte.kes_sonra = None
    sahte.soru_sayisi = 0
    capsys.readouterr()
    cli.main(["olc", "-c", yol, "--devam"])
    assert sahte.soru_sayisi == 2  # yalnız eksik 2 sorgu soruldu
    olcumler, ciftler = _durumlar(tmp_path)
    assert olcumler == [(1, "tamam")]  # yeni ölçüm açılmadı
    assert len(ciftler) == 6 and set(ciftler.values()) == {1}  # her (soru, tekrar) tam bir kez
    assert "Ölçüm #1 sürdürülüyor: 2 eksik sorgu" in capsys.readouterr().out


def test_api_hatasi_da_yarim_birakir(sahte, tmp_path, config):
    sahte.hata_sonra = 3
    with pytest.raises(RuntimeError):
        cli.main(["olc", "-c", config()])
    olcumler, ciftler = _durumlar(tmp_path)
    assert olcumler == [(1, "yarim")] and sum(ciftler.values()) == 3


def test_butceyle_yarim_kalan_devamla_tamamlanir(sahte, tmp_path, config):
    yol = config()
    cli.main(["olc", "-c", yol, "--max-maliyet", "0.005"])  # 2 cevapta durur
    cli.main(["olc", "-c", yol, "--devam"])
    olcumler, ciftler = _durumlar(tmp_path)
    assert olcumler == [(1, "tamam")] and len(ciftler) == 6 and set(ciftler.values()) == {1}


def test_yarim_olcum_raporu_uyari_icerir(sahte, tmp_path, config, capsys):
    cli.main(["olc", "-c", config(), "--max-maliyet", "0.005"])
    rapor = (_db(tmp_path).parent / "rapor.html").read_text(encoding="utf-8")
    assert "Bu ölçüm tamamlanmadı: 2/6 cevap" in rapor
    assert "Ölçüm tamamlanmadı: 2/6 cevap" in capsys.readouterr().out
    cli.main(["rapor", "-c", config()])
    assert "Bu ölçüm tamamlanmadı: 2/6 cevap" in (_db(tmp_path).parent / "rapor.html").read_text(encoding="utf-8")


def test_devam_edilecek_olcum_yoksa_anlasilir_mesaj(sahte, tmp_path, config):
    with pytest.raises(SystemExit) as e:
        cli.main(["olc", "-c", config(), "--devam"])
    assert "yarım ölçüm yok" in str(e.value.code)
    cli.main(["olc", "-c", config()])  # tamamlanmış ölçüm devam edilemez
    with pytest.raises(SystemExit) as e:
        cli.main(["olc", "-c", config(), "--devam"])
    assert "yarım ölçüm yok" in str(e.value.code)


def test_soru_seti_degisince_devam_eslesmez(sahte, tmp_path, config):
    cli.main(["olc", "-c", config(), "--max-maliyet", "0.005"])
    with pytest.raises(SystemExit) as e:
        cli.main(["olc", "-c", config(sorular=["Bambaşka soru?"]), "--devam"])
    assert "yarım ölçüm yok" in str(e.value.code)


def test_farkli_modelle_devam_reddedilir(sahte, tmp_path, config):
    cli.main(["olc", "-c", config(), "--max-maliyet", "0.005"])
    with pytest.raises(SystemExit) as e:
        cli.main(["olc", "-c", config(), "--devam", "--arama"])
    assert "farklı ayarlarla" in str(e.value.code)


def test_devam_dry_run_eksikleri_tahmin_eder(sahte, tmp_path, config, capsys):
    yol = config()
    cli.main(["olc", "-c", yol, "--max-maliyet", "0.005"])
    sahte.soru_sayisi = 0
    capsys.readouterr()
    cli.main(["olc", "-c", yol, "--devam", "--dry-run"])
    cikti = capsys.readouterr().out
    assert sahte.soru_sayisi == 0
    assert "Yarım ölçüm #1: 4 eksik sorgu" in cikti and "Sorgu sayısı          : 4" in cikti
