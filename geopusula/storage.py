"""Ölçüm sonuçlarını SQLite veritabanında saklar."""

from __future__ import annotations

import json
import sqlite3
from datetime import datetime
from pathlib import Path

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


class Depo:
    def __init__(self, yol: str | Path):
        Path(yol).parent.mkdir(parents=True, exist_ok=True)
        self.db = sqlite3.connect(yol)
        self.db.executescript(SEMA)

    def olcum_baslat(self, saglayici: str, model: str, arama: bool, demo: bool) -> int:
        cur = self.db.execute(
            "INSERT INTO olcum (baslangic, saglayici, model, arama, demo) VALUES (?,?,?,?,?)",
            (datetime.now().isoformat(timespec="seconds"), saglayici, model, int(arama), int(demo)),
        )
        self.db.commit()
        return cur.lastrowid

    def cevap_ekle(self, olcum_id: int, soru: str, tekrar_no: int, c: Cevap) -> None:
        self.db.execute(
            "INSERT INTO cevap (olcum_id, soru, tekrar_no, metin, kaynaklar, sorgular,"
            " girdi_token, cikti_token, sure_ms, zaman)"
            " VALUES (?,?,?,?,?,?,?,?,?,?)",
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
            ),
        )
        self.db.commit()

    def son_olcum(self) -> dict | None:
        row = self.db.execute(
            "SELECT id, baslangic, saglayici, model, arama, demo FROM olcum ORDER BY id DESC LIMIT 1"
        ).fetchone()
        if not row:
            return None
        return dict(zip(["id", "baslangic", "saglayici", "model", "arama", "demo"], row, strict=True))

    def cevaplar(self, olcum_id: int) -> list[dict]:
        rows = self.db.execute(
            "SELECT soru, tekrar_no, metin, kaynaklar, sorgular, girdi_token, cikti_token, sure_ms"
            " FROM cevap WHERE olcum_id=? ORDER BY id",
            (olcum_id,),
        ).fetchall()
        out = []
        for soru, tno, metin, kay, sor, gt, ct, ms in rows:
            out.append(
                {
                    "soru": soru,
                    "tekrar_no": tno,
                    "cevap": Cevap(
                        metin=metin,
                        kaynaklar=[Kaynak(**k) for k in json.loads(kay)],
                        arama_sorgulari=json.loads(sor),
                        girdi_token=gt,
                        cikti_token=ct,
                        sure_ms=ms,
                    ),
                }
            )
        return out

    def kapat(self) -> None:
        self.db.close()
