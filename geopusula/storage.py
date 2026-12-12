"""Ölçüm sonuçlarını SQLite veritabanında saklar."""

from __future__ import annotations

import json
import sqlite3
from datetime import datetime
from pathlib import Path

from . import __version__
from .providers.base import Cevap, Kaynak

SEMA = """
CREATE TABLE IF NOT EXISTS olcum (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    baslangic   TEXT NOT NULL,
    saglayici   TEXT NOT NULL,
    model       TEXT NOT NULL,
    arama       INTEGER NOT NULL,
    demo        INTEGER NOT NULL DEFAULT 0
);
CREATE TABLE IF NOT EXISTS cevap (
    id           INTEGER PRIMARY KEY AUTOINCREMENT,
    olcum_id     INTEGER NOT NULL REFERENCES olcum(id),
    soru         TEXT NOT NULL,
    tekrar_no    INTEGER NOT NULL,
    metin        TEXT NOT NULL,
    kaynaklar    TEXT NOT NULL,
    sorgular     TEXT NOT NULL,
    girdi_token  INTEGER NOT NULL,
    cikti_token  INTEGER NOT NULL,
    sure_ms      INTEGER NOT NULL,
    zaman        TEXT NOT NULL
);
"""


# Geriye uyumlu migrasyon: eski veritabanlarında olmayan sütunlar (tablo, sütun, tanım).
# Eski ölçümler 'tamam' sayılır.
EK_SUTUNLAR = [
    ("olcum", "durum", "TEXT DEFAULT 'tamam'"),  # suruyor | yarim | tamam
    ("olcum", "proje", "TEXT"),
    ("olcum", "config_ozet", "TEXT"),  # soru listesi + markaların SHA-256 özeti (devam ve trend için)
    ("olcum", "surum", "TEXT"),  # ölçümü yapan GEO Pusula sürümü
    # Çoklu sağlayıcı: her cevabın sağlayıcısı ve modeli. Eski satırlarda boştur; ölçüm kaydındaki değer kullanılır.
    ("cevap", "saglayici", "TEXT"),
    ("cevap", "model", "TEXT"),
    ("cevap", "arama_sayisi", "INTEGER"),  # faturalı arama; boşsa sorgu sayısı
]

OLCUM_ALANLARI = ["id", "baslangic", "saglayici", "model", "arama", "demo", "durum", "proje", "config_ozet", "surum"]


class Depo:
    def __init__(self, yol: str | Path):
        Path(yol).parent.mkdir(parents=True, exist_ok=True)
        self.db = sqlite3.connect(yol)
        self.db.executescript(SEMA)
        self._migrasyon()

    def _migrasyon(self) -> None:
        for tablo, sutun, tanim in EK_SUTUNLAR:
            mevcut = {r[1] for r in self.db.execute(f"PRAGMA table_info({tablo})")}
            if sutun not in mevcut:
                self.db.execute(f"ALTER TABLE {tablo} ADD COLUMN {sutun} {tanim}")
        self.db.commit()

    def olcum_baslat(
        self,
        saglayici: str,
        model: str,
        arama: bool,
        demo: bool,
        proje: str | None = None,
        config_ozet: str | None = None,
    ) -> int:
        cur = self.db.execute(
            "INSERT INTO olcum (baslangic, saglayici, model, arama, demo, durum, proje, config_ozet, surum)"
            " VALUES (?,?,?,?,?,?,?,?,?)",
            (
                datetime.now().isoformat(timespec="seconds"),
                saglayici,
                model,
                int(arama),
                int(demo),
                "suruyor",
                proje,
                config_ozet,
                __version__,
            ),
        )
        self.db.commit()
        return cur.lastrowid

    def durum_yaz(self, olcum_id: int, durum: str) -> None:
        if durum not in ("suruyor", "yarim", "tamam"):
            raise ValueError(f"Geçersiz durum: {durum}")
        self.db.execute("UPDATE olcum SET durum=? WHERE id=?", (durum, olcum_id))
        self.db.commit()

    def ortalama_kullanim(self, model: str, arama: bool) -> tuple[int, float, float, float] | None:
        """Bu model ve modla alınmış cevapları olan son gerçek (demo olmayan) ölçümde, o modelin sorgu başı
        ortalamaları. Döner: (olcum_id, girdi_token, cikti_token, arama_sayisi) ya da None.
        """
        kosul = "COALESCE(c.model, o.model)=? AND o.arama=? AND o.demo=0"
        row = self.db.execute(
            f"SELECT o.id FROM cevap c JOIN olcum o ON o.id=c.olcum_id WHERE {kosul} ORDER BY o.id DESC LIMIT 1",
            (model, int(arama)),
        ).fetchone()
        if not row:
            return None
        oid = row[0]
        satirlar = self.db.execute(
            f"SELECT c.girdi_token, c.cikti_token, c.sorgular, c.arama_sayisi FROM cevap c"
            f" JOIN olcum o ON o.id=c.olcum_id WHERE c.olcum_id=? AND {kosul}",
            (oid, model, int(arama)),
        ).fetchall()
        n = len(satirlar)
        aramalar = [a if a is not None else len(json.loads(sor)) for _, _, sor, a in satirlar]
        return oid, sum(r[0] for r in satirlar) / n, sum(r[1] for r in satirlar) / n, sum(aramalar) / n

    def cevap_ekle(
        self,
        olcum_id: int,
        soru: str,
        tekrar_no: int,
        c: Cevap,
        saglayici: str | None = None,
        model: str | None = None,
    ) -> None:
        """Cevabı kaydeder. Model: cevabı fiilen üreten model (c.model), bilinmiyorsa istenen model."""
        self.db.execute(
            "INSERT INTO cevap (olcum_id, soru, tekrar_no, metin, kaynaklar, sorgular,"
            " girdi_token, cikti_token, sure_ms, zaman, saglayici, model, arama_sayisi)"
            " VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)",
            (
                olcum_id,
                soru,
                tekrar_no,
                c.metin,
                json.dumps([k.__dict__ for k in c.kaynaklar], ensure_ascii=False),
                json.dumps(c.arama_sorgulari, ensure_ascii=False),
                c.girdi_token,
                c.cikti_token,
                c.sure_ms,
                datetime.now().isoformat(timespec="seconds"),
                saglayici,
                c.model or model,
                c.arama_sayisi,
            ),
        )
        self.db.commit()

    def olcum(self, olcum_id: int) -> dict | None:
        row = self.db.execute(f"SELECT {', '.join(OLCUM_ALANLARI)} FROM olcum WHERE id=?", (olcum_id,)).fetchone()
        return dict(zip(OLCUM_ALANLARI, row, strict=True)) if row else None

    def son_yarim_olcum(self, config_ozet: str, demo: bool = False) -> dict | None:
        """Aynı yapılandırma özetine sahip son 'yarim' ölçüm."""
        row = self.db.execute(
            f"SELECT {', '.join(OLCUM_ALANLARI)} FROM olcum WHERE durum='yarim' AND config_ozet=? AND demo=?"
            " ORDER BY id DESC LIMIT 1",
            (config_ozet, int(demo)),
        ).fetchone()
        return dict(zip(OLCUM_ALANLARI, row, strict=True)) if row else None

    def cevaplanan(self, olcum_id: int) -> set[tuple[str, str, int]]:
        """Ölçümde zaten cevabı olan (sağlayıcı, soru, tekrar_no) üçlüleri."""
        return {
            (sag, s, t)
            for sag, s, t in self.db.execute(
                "SELECT COALESCE(c.saglayici, o.saglayici), c.soru, c.tekrar_no FROM cevap c"
                " JOIN olcum o ON o.id=c.olcum_id WHERE c.olcum_id=?",
                (olcum_id,),
            )
        }

    def olcumler(self, durum: str | None = "tamam", demo: bool = False) -> list[dict]:
        """Ölçümler, eskiden yeniye. durum=None ise hepsi."""
        sorgu = f"SELECT {', '.join(OLCUM_ALANLARI)} FROM olcum WHERE demo=?"
        parametreler: list = [int(demo)]
        if durum is not None:
            sorgu += " AND durum=?"
            parametreler.append(durum)
        rows = self.db.execute(sorgu + " ORDER BY baslangic, id", parametreler).fetchall()
        return [dict(zip(OLCUM_ALANLARI, r, strict=True)) for r in rows]

    def soru_kumesi(self, olcum_id: int) -> set[str]:
        return {r[0] for r in self.db.execute("SELECT DISTINCT soru FROM cevap WHERE olcum_id=?", (olcum_id,))}

    def son_olcum(self) -> dict | None:
        row = self.db.execute(f"SELECT {', '.join(OLCUM_ALANLARI)} FROM olcum ORDER BY id DESC LIMIT 1").fetchone()
        if not row:
            return None
        return dict(zip(OLCUM_ALANLARI, row, strict=True))

    def cevaplar(self, olcum_id: int) -> list[dict]:
        rows = self.db.execute(
            "SELECT c.soru, c.tekrar_no, c.metin, c.kaynaklar, c.sorgular, c.girdi_token, c.cikti_token, c.sure_ms,"
            " COALESCE(c.saglayici, o.saglayici), COALESCE(c.model, o.model), c.arama_sayisi"
            " FROM cevap c JOIN olcum o ON o.id=c.olcum_id WHERE c.olcum_id=? ORDER BY c.id",
            (olcum_id,),
        ).fetchall()
        out = []
        for soru, tno, metin, kay, sor, gt, ct, ms, sag, model, arama in rows:
            out.append(
                {
                    "soru": soru,
                    "tekrar_no": tno,
                    "saglayici": sag,
                    "model": model,
                    "cevap": Cevap(
                        metin=metin,
                        kaynaklar=[Kaynak(**k) for k in json.loads(kay)],
                        arama_sorgulari=json.loads(sor),
                        girdi_token=gt,
                        cikti_token=ct,
                        sure_ms=ms,
                        arama_sayisi=arama,
                        model=model,
                    ),
                }
            )
        return out

    def kapat(self) -> None:
        self.db.close()
