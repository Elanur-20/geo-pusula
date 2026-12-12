"""Komut satırı arayüzü.

    python -m geopusula demo                        # API anahtarsız deneme (sahte veri)
    python -m geopusula olc   -c config/ornek.yaml  # gerçek ölçüm
    python -m geopusula rapor -c config/ornek.yaml  # son ölçümden raporu yeniden üret
"""
from __future__ import annotations

import argparse
import os
import re
import sys
import time
import webbrowser
from pathlib import Path

from . import __version__
from .analyzer import analiz_et, normallestir
from .config import Ayarlar, yukle
from .cost import hesapla
from .report import csv_yaz, html_rapor
from .storage import Depo

KOK = Path(__file__).resolve().parent.parent


def _env_yukle(yol: Path = KOK / ".env") -> None:
    """Basit .env okuyucu (ek paket gerektirmez)."""
    if not yol.exists():
        return
    for satir in yol.read_text(encoding="utf-8").splitlines():
        satir = satir.strip()
        if satir and not satir.startswith("#") and "=" in satir:
            k, v = satir.split("=", 1)
            os.environ.setdefault(k.strip(), v.strip().strip('"').strip("'"))


def _klasor(ayarlar: Ayarlar, demo: bool) -> Path:
    ad = re.sub(r"[^a-z0-9]+", "-", normallestir(ayarlar.proje)).strip("-") or "proje"
    return KOK / "cikti" / (ad + ("-demo" if demo else ""))


def _olc(ayarlar: Ayarlar, saglayici, demo: bool, bekleme: float) -> Path:
    klasor = _klasor(ayarlar, demo)
    depo = Depo(klasor / "olcumler.db")
    oid = depo.olcum_baslat(saglayici.ad, ayarlar.model if not demo else "demo", ayarlar.arama, demo)
    toplam = len(ayarlar.sorular) * ayarlar.tekrar
    print(f"→ {toplam} sorgu yapılacak ({len(ayarlar.sorular)} soru × {ayarlar.tekrar} tekrar). Model: {ayarlar.model}, arama: {'açık' if ayarlar.arama else 'kapalı'}")
    i = 0
    for soru in ayarlar.sorular:
        for t in range(1, ayarlar.tekrar + 1):
            i += 1
            print(f"  [{i}/{toplam}] {soru[:70]}")
            depo.cevap_ekle(oid, soru, t, saglayici.sor(soru))
            if bekleme and i < toplam:
                time.sleep(bekleme)
    depo.kapat()
    return klasor


def _rapor(ayarlar: Ayarlar, demo: bool, ac: bool) -> Path:
    klasor = _klasor(ayarlar, demo)
    depo = Depo(klasor / "olcumler.db")
    olcum = depo.son_olcum()
    if not olcum:
        sys.exit("Bu proje için kayıtlı ölçüm yok. Önce 'olc' komutunu çalıştırın.")
    a = analiz_et(ayarlar, depo.cevaplar(olcum["id"]))
    depo.kapat()
    m = hesapla(a, ayarlar.fiyat)
    yol = klasor / "rapor.html"
    html_rapor(ayarlar, a, m, olcum, yol)
    csv_yaz(a, klasor)
    benim = next(x for x in a.markalar if x.ad == ayarlar.marka.ad)
    print(f"\n✓ Rapor: {yol}")
    print(f"  {ayarlar.marka.ad} görünürlüğü: %{benim.gorunurluk * 100:.1f} · ses payı: %{benim.ses_payi * 100:.1f} · "
          f"sorgu başı maliyet: {m.sorgu_basi_usd:.5f} $")
    if ac:
        webbrowser.open(yol.as_uri())
    return yol


def main(argv: list[str] | None = None) -> None:
    p = argparse.ArgumentParser(prog="geopusula", description="Yapay zekâ cevaplarında marka görünürlüğü ölçer.")
    p.add_argument("--version", action="version", version=f"GEO Pusula {__version__}")
    alt = p.add_subparsers(dest="komut", required=True)

    d = alt.add_parser("demo", help="API anahtarı olmadan sahte verilerle deneme")
    d.add_argument("-c", "--config", default=str(KOK / "config" / "ornek_spor_ayakkabi.yaml"))
    d.add_argument("--ac", action="store_true", help="Raporu tarayıcıda aç")

    o = alt.add_parser("olc", help="Gemini API ile gerçek ölçüm yap ve rapor üret")
    o.add_argument("-c", "--config", required=True)
    o.add_argument("--arama", action="store_true", help="Google arama ile cevapla (faturalandırma gerekir)")
    o.add_argument("--model", help="Yapılandırmadaki modeli geçersiz kıl")
    o.add_argument("--tekrar", type=int, help="Yapılandırmadaki tekrar sayısını geçersiz kıl")
    o.add_argument("--ac", action="store_true")

    r = alt.add_parser("rapor", help="Son ölçümden raporu yeniden üret")
    r.add_argument("-c", "--config", required=True)
    r.add_argument("--demo", action="store_true", help="Demo ölçümünün raporunu üret")
    r.add_argument("--ac", action="store_true")

    for akis in (sys.stdout, sys.stderr):  # Windows konsolunda Türkçe/emoji karakter hatasını önler
        try:
            akis.reconfigure(errors="replace")
        except (AttributeError, ValueError):
            pass
    args = p.parse_args(argv)
    ayarlar = yukle(args.config)

    if args.komut == "demo":
        from .providers.demo import DemoSaglayici
        print("⚠ DEMO modu: cevaplar sahtedir, sonuçlar gerçek değildir.")
        _olc(ayarlar, DemoSaglayici(ayarlar), demo=True, bekleme=0)
        _rapor(ayarlar, demo=True, ac=args.ac)
    elif args.komut == "olc":
        _env_yukle()
        if args.arama:
            ayarlar.arama = True
        if args.model:
            ayarlar.model = args.model
        if args.tekrar:
            ayarlar.tekrar = args.tekrar
        from .providers.gemini import GeminiSaglayici
        saglayici = GeminiSaglayici(ayarlar.model, arama=ayarlar.arama)
        _olc(ayarlar, saglayici, demo=False, bekleme=ayarlar.bekleme_saniye)
        _rapor(ayarlar, demo=False, ac=args.ac)
    else:
        _rapor(ayarlar, demo=args.demo, ac=args.ac)


if __name__ == "__main__":
    main()
