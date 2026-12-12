"""Komut satırı arayüzü.

    geo-pusula demo                        # API anahtarsız deneme (sahte veri)
    geo-pusula init  markam.yaml           # açıklamalı yapılandırma şablonu oluştur
    geo-pusula olc   -c config/ornek.yaml  # gerçek ölçüm
    geo-pusula rapor -c config/ornek.yaml  # son ölçümden raporu yeniden üret
    geo-pusula trend -c config/ornek.yaml  # zaman içinde görünürlük

`python -m geopusula ...` de aynı şekilde çalışır.
"""

from __future__ import annotations

import argparse
import os
import re
import sys
import time
import webbrowser
from dataclasses import dataclass
from importlib import resources
from pathlib import Path

from . import __version__
from .analyzer import analiz_et, normallestir
from .config import Ayarlar, YapilandirmaHatasi, config_ozeti, yukle
from .cost import Tahmin, hesapla, tahmin_et, tek_cevap_maliyeti
from .report import csv_yaz, html_rapor, json_yaz
from .sablon import sablon_yaz
from .storage import Depo

KOK = Path(__file__).resolve().parent.parent  # repo kökü (editable kurulumda); pip kurulumunda anlamsız olabilir
ORNEK_CONFIG = "ornek_spor_ayakkabi.yaml"
ONAY_ESIGI_USD = 1.0  # tahmini maliyet bunu aşarsa başlamadan onay istenir


def _env_dosyalari() -> list[Path]:
    """.env arama sırası: önce çalışma dizini, sonra repo kökü."""
    adaylar = [Path.cwd() / ".env", KOK / ".env"]
    sonuc: list[Path] = []
    for yol in adaylar:
        if yol.resolve() not in [s.resolve() for s in sonuc]:
            sonuc.append(yol)
    return sonuc


def _env_yukle(yollar: list[Path] | None = None) -> None:
    """Basit .env okuyucu (ek paket gerektirmez).

    Tanımlı ortam değişkenleri ezilmez; birden çok dosyada aynı anahtar varsa ilk bulunan kazanır.
    """
    for yol in yollar if yollar is not None else _env_dosyalari():
        if not yol.is_file():
            continue
        for satir in yol.read_text(encoding="utf-8").splitlines():
            satir = satir.strip()
            if satir and not satir.startswith("#") and "=" in satir:
                k, v = satir.split("=", 1)
                os.environ.setdefault(k.strip(), v.strip().strip('"').strip("'"))


def _onay(soru: str) -> bool:
    """Kullanıcıdan e/H onayı alır; etkileşimsiz ortamda (EOF) 'hayır' sayılır."""
    try:
        return input(soru).strip().lower() in ("e", "evet", "y", "yes")
    except EOFError:
        return False


def _ornek_config_yukle() -> Ayarlar:
    """Paketle gelen örnek yapılandırmayı okur (pip ile kurulunca da çalışır)."""
    kaynak = resources.files("geopusula") / "ornekler" / ORNEK_CONFIG
    with resources.as_file(kaynak) as yol:
        return yukle(yol)


def _klasor(ayarlar: Ayarlar, demo: bool) -> Path:
    """Çıktılar çalışma dizinindeki cikti/ klasörüne yazılır."""
    ad = re.sub(r"[^a-z0-9]+", "-", normallestir(ayarlar.proje)).strip("-") or "proje"
    return Path.cwd() / "cikti" / (ad + ("-demo" if demo else ""))


@dataclass
class OlcumSonucu:
    klasor: Path
    olcum_id: int
    durum: str  # tamam | yarim
    yapilan: int
    harcanan_usd: float


def _tum_isler(ayarlar: Ayarlar) -> list[tuple[str, int]]:
    return [(soru, t) for soru in ayarlar.sorular for t in range(1, ayarlar.tekrar + 1)]


def _devam_bul(ayarlar: Ayarlar) -> tuple[int, list[tuple[str, int]]]:
    """Aynı config özetine sahip son yarım ölçümü ve eksik (soru, tekrar_no) çiftlerini bulur."""
    db = _klasor(ayarlar, demo=False) / "olcumler.db"
    if not db.exists():
        sys.exit("Devam edilecek yarım ölçüm yok: bu proje için hiç ölçüm yapılmamış.")
    depo = Depo(db)
    try:
        olcum = depo.son_yarim_olcum(config_ozeti(ayarlar))
        if not olcum:
            sys.exit(
                "Devam edilecek yarım ölçüm yok. (Soru listesi ya da markalar değiştiyse eski ölçüm "
                "bu yapılandırmayla eşleşmez.)"
            )
        if olcum["model"] != ayarlar.model or bool(olcum["arama"]) != ayarlar.arama:
            sys.exit(
                f"Yarım ölçüm #{olcum['id']} farklı ayarlarla başlamış (model: {olcum['model']}, "
                f"arama: {'açık' if olcum['arama'] else 'kapalı'}). Aynı ayarlarla devam edin."
            )
        cevaplanan = depo.cevaplanan(olcum["id"])
    finally:
        depo.kapat()
    return olcum["id"], [is_ for is_ in _tum_isler(ayarlar) if is_ not in cevaplanan]


def _olc(
    ayarlar: Ayarlar,
    saglayici,
    demo: bool,
    bekleme: float,
    butce_usd: float | None = None,
    tahmini_sorgu_usd: float = 0.0,
    devam: tuple[int, list[tuple[str, int]]] | None = None,
) -> OlcumSonucu:
    """Soruları sorar ve her cevabı hemen kaydeder.

    `devam` verilirse (ölçüm no, eksik çiftler) yeni ölçüm açılmaz; yalnız eksikler sorulur.
    Bütçe verilirse bir sonraki sorgunun tahmini maliyeti sınırı aşacaksa ölçüm durur ve 'yarim' işaretlenir.
    Bütçe bu çalıştırmada harcanan tutara uygulanır.
    Ctrl+C ya da beklenmeyen bir hata da ölçümü 'yarim' bırakır (o ana kadarki cevaplar kayıtlıdır).
    """
    klasor = _klasor(ayarlar, demo)
    depo = Depo(klasor / "olcumler.db")
    if devam:
        oid, isler = devam
        depo.durum_yaz(oid, "suruyor")
        print(f"→ Ölçüm #{oid} sürdürülüyor: {len(isler)} eksik sorgu.")
    else:
        oid = depo.olcum_baslat(
            saglayici.ad,
            ayarlar.model if not demo else "demo",
            ayarlar.arama,
            demo,
            proje=ayarlar.proje,
            config_ozet=config_ozeti(ayarlar),
        )
        isler = _tum_isler(ayarlar)
    toplam = len(isler)
    arama = "açık" if ayarlar.arama else "kapalı"
    print(
        f"→ {toplam} sorgu yapılacak ({len(ayarlar.sorular)} soru × {ayarlar.tekrar} tekrar). "
        f"Model: {ayarlar.model}, arama: {arama}"
    )
    if butce_usd is not None:
        print(f"  Bütçe sınırı: {butce_usd:.4f} $")
    yapilan, harcanan = 0, 0.0
    durum = "yarim"
    try:
        for soru, t in isler:
            if butce_usd is not None:
                # İlk cevaplardan sonra gerçek ortalama, öncesinde tahmin kullanılır.
                sonraki = max(tahmini_sorgu_usd, harcanan / yapilan) if yapilan else tahmini_sorgu_usd
                if harcanan + sonraki > butce_usd:
                    print(
                        f"\n■ Bütçe sınırına gelindi: {yapilan}/{toplam} sorgu yapıldı, "
                        f"{harcanan:.4f} $ harcandı (sınır {butce_usd:.4f} $). Ölçüm 'yarım' olarak kaydedildi.\n"
                        f"  Kalanı için: geo-pusula olc -c <config> --devam"
                    )
                    return OlcumSonucu(klasor, oid, "yarim", yapilan, harcanan)
            yapilan += 1
            print(f"  [{yapilan}/{toplam}] {soru[:70]}")
            cevap = saglayici.sor(soru)
            depo.cevap_ekle(oid, soru, t, cevap)
            harcanan += tek_cevap_maliyeti(cevap, ayarlar.fiyat)
            if bekleme and yapilan < toplam:
                time.sleep(bekleme)
        durum = "tamam"
        return OlcumSonucu(klasor, oid, durum, yapilan, harcanan)
    finally:
        depo.durum_yaz(oid, durum)
        depo.kapat()


def _tahmin(ayarlar: Ayarlar, sorgu_sayisi: int) -> Tahmin:
    """Önceki ölçüm varsa onun sorgu başı ortalamasıyla, yoksa config varsayılanlarıyla tahmin."""
    db = _klasor(ayarlar, demo=False) / "olcumler.db"
    onceki = None
    if db.exists():  # dry-run klasör ya da veritabanı oluşturmasın
        depo = Depo(db)
        onceki = depo.ortalama_kullanim(ayarlar.model, ayarlar.arama)
        depo.kapat()
    if onceki:
        oid, girdi, cikti, arama = onceki
        kaynak = f"aynı model ve modla yapılmış önceki ölçüm (#{oid}) ortalaması"
        if not ayarlar.arama:
            arama = 0.0
    else:
        girdi, cikti = ayarlar.tahmini_girdi_token, ayarlar.tahmini_cikti_token
        arama = ayarlar.tahmini_arama if ayarlar.arama else 0.0
        kaynak = "yapılandırmadaki varsayılan değerler"
    return tahmin_et(sorgu_sayisi, girdi, cikti, arama, ayarlar.fiyat, kaynak)


def _tahmin_yazdir(t: Tahmin, ayarlar: Ayarlar) -> None:
    f = ayarlar.fiyat
    print(f"Tahmini maliyet ({ayarlar.model}, arama {'açık' if ayarlar.arama else 'kapalı'})")
    tam = len(ayarlar.sorular) * ayarlar.tekrar
    aciklama = f"{len(ayarlar.sorular)} soru × {ayarlar.tekrar} tekrar"
    if t.sorgu_sayisi != tam:
        aciklama = f"{tam} sorgunun eksik kalanı"
    print(f"  Sorgu sayısı          : {t.sorgu_sayisi} ({aciklama})")
    print(f"  Tahmini token         : {t.girdi_token:,} girdi / {t.cikti_token:,} çıktı".replace(",", "."))
    print(f"  Token maliyeti        : {t.token_usd:.4f} $")
    print(f"  Tahmini arama         : {t.arama_sayisi:.0f} → {t.arama_usd:.4f} $")
    print(f"  Toplam (kota hariç)   : {t.toplam_usd:.4f} $  (sorgu başı {t.sorgu_basi_usd:.5f} $)")
    print(
        f"  Ücretsiz kota düşülünce: {t.ucretsiz_kotayla_usd:.4f} $  (aylık {f.aylik_ucretsiz_arama} arama varsayımı)"
    )
    print(f"  Dayanak: {t.kaynak}. Gerçek maliyet farklı olabilir.")


def _rapor(ayarlar: Ayarlar, demo: bool, ac: bool, olcum_id: int | None = None) -> Path:
    klasor = _klasor(ayarlar, demo)
    depo = Depo(klasor / "olcumler.db")
    olcum = depo.olcum(olcum_id) if olcum_id is not None else depo.son_olcum()
    if not olcum:
        sys.exit("Bu proje için kayıtlı ölçüm yok. Önce 'olc' komutunu çalıştırın.")
    a = analiz_et(ayarlar, depo.cevaplar(olcum["id"]))
    depo.kapat()
    m = hesapla(a, ayarlar.fiyat)
    yol = klasor / "rapor.html"
    olcum["beklenen"] = len(ayarlar.sorular) * ayarlar.tekrar
    html_rapor(ayarlar, a, m, olcum, yol)
    csv_yaz(a, klasor)
    json_yaz(ayarlar, a, m, olcum, klasor)
    benim = next(x for x in a.markalar if x.ad == ayarlar.marka.ad)
    print(f"\n✓ Rapor: {yol}")
    if olcum.get("durum", "tamam") != "tamam":
        print(f"  ⚠ Ölçüm tamamlanmadı: {a.toplam_cevap}/{olcum['beklenen']} cevap. Sürdürmek için: --devam")
    print(
        f"  {ayarlar.marka.ad} görünürlüğü: %{benim.gorunurluk * 100:.1f} · ses payı: %{benim.ses_payi * 100:.1f} · "
        f"sorgu başı maliyet: {m.sorgu_basi_usd:.5f} $"
    )
    if ac:
        webbrowser.open(yol.as_uri())
    return yol


def _trend(ayarlar: Ayarlar, tum_olcumler: bool, ac: bool) -> Path:
    from .trend import trend_csv, trend_hesapla, trend_html

    klasor = _klasor(ayarlar, demo=False)
    db = klasor / "olcumler.db"
    if not db.exists():
        sys.exit("Bu proje için kayıtlı ölçüm yok. Önce 'olc' komutunu çalıştırın.")
    depo = Depo(db)
    try:
        sonuc = trend_hesapla(ayarlar, depo, tum_olcumler=tum_olcumler)
    finally:
        depo.kapat()
    yol = klasor / "trend.html"
    trend_html(ayarlar, sonuc, yol)
    trend_csv(ayarlar, sonuc, klasor / "trend.csv")
    for u in sonuc.uyarilar:
        print(f"⚠ {u}")
    olcum_sayisi = sum(len(s.noktalar) for s in sonuc.seriler)
    print(f"✓ Trend: {yol} ({olcum_sayisi} ölçüm, {len(sonuc.seriler)} seri)")
    if ac:
        webbrowser.open(yol.as_uri())
    return yol


def main(argv: list[str] | None = None) -> None:
    p = argparse.ArgumentParser(prog="geo-pusula", description="Yapay zekâ cevaplarında marka görünürlüğü ölçer.")
    p.add_argument("--version", action="version", version=f"GEO Pusula {__version__}")
    alt = p.add_subparsers(dest="komut", required=True)

    d = alt.add_parser("demo", help="API anahtarı olmadan sahte verilerle deneme")
    d.add_argument("-c", "--config", help="Verilmezse paketle gelen örnek yapılandırma kullanılır")
    d.add_argument("--ac", action="store_true", help="Raporu tarayıcıda aç")

    o = alt.add_parser("olc", help="Gemini API ile gerçek ölçüm yap ve rapor üret")
    o.add_argument("-c", "--config", required=True)
    o.add_argument("--arama", action="store_true", help="Google arama ile cevapla (faturalandırma gerekir)")
    o.add_argument("--model", help="Yapılandırmadaki modeli geçersiz kıl")
    o.add_argument("--tekrar", type=int, help="Yapılandırmadaki tekrar sayısını geçersiz kıl")
    o.add_argument("--ac", action="store_true")
    o.add_argument("--devam", action="store_true", help="Aynı yapılandırmanın son yarım ölçümünü tamamla")
    o.add_argument("--dry-run", action="store_true", help="API çağırmadan tahmini sorgu sayısı ve maliyeti göster")
    o.add_argument("--max-maliyet", type=float, metavar="USD", help="Bu tutara gelince ölçümü durdur (config'i ezer)")
    o.add_argument("--evet", action="store_true", help=f"{ONAY_ESIGI_USD:.0f} $ üzeri tahminde onay sorma")

    r = alt.add_parser("rapor", help="Son ölçümden raporu yeniden üret")
    r.add_argument("-c", "--config", required=True)
    r.add_argument("--demo", action="store_true", help="Demo ölçümünün raporunu üret")
    r.add_argument("--ac", action="store_true")

    t = alt.add_parser("trend", help="Aynı soru setiyle yapılmış ölçümlerin zaman içindeki görünürlüğü")
    t.add_argument("-c", "--config", required=True)
    t.add_argument("--tum-olcumler", action="store_true", help="Soru seti farklı eski ölçümleri de göster")
    t.add_argument("--ac", action="store_true")

    i = alt.add_parser("init", help="Açıklamalı, boş bir yapılandırma dosyası oluştur")
    i.add_argument(
        "dosya", nargs="?", default="markam.yaml", help="Oluşturulacak YAML dosyası (varsayılan: markam.yaml)"
    )
    i.add_argument("--zorla", action="store_true", help="Dosya varsa üzerine yaz")

    for akis in (sys.stdout, sys.stderr):  # Windows konsolunda Türkçe/emoji karakter hatasını önler
        try:
            akis.reconfigure(errors="replace")
        except (AttributeError, ValueError):
            pass
    args = p.parse_args(argv)

    if args.komut == "init":
        try:
            yol = sablon_yaz(args.dosya, zorla=args.zorla)
        except FileExistsError as e:
            sys.exit(f"✗ {e}")
        print(f"✓ Şablon oluşturuldu: {yol}")
        print(f"  Düzenledikten sonra önce maliyeti görün: geo-pusula olc -c {yol} --dry-run")
        return

    if getattr(args, "tekrar", None) is not None and args.tekrar < 1:
        p.error("--tekrar en az 1 olmalı.")
    if getattr(args, "max_maliyet", None) is not None and args.max_maliyet <= 0:
        p.error("--max-maliyet 0'dan büyük olmalı.")
    try:
        ayarlar = yukle(args.config) if args.config else _ornek_config_yukle()
    except (YapilandirmaHatasi, FileNotFoundError) as e:
        sys.exit(f"✗ Yapılandırma hatası: {e}")
    for uyari in ayarlar.uyarilar:
        print(f"⚠ {uyari}", file=sys.stderr)

    if args.komut == "demo":
        from .providers.demo import DemoSaglayici

        print("⚠ DEMO modu: cevaplar sahtedir, sonuçlar gerçek değildir.")
        _olc(ayarlar, DemoSaglayici(ayarlar), demo=True, bekleme=0)
        _rapor(ayarlar, demo=True, ac=args.ac)
    elif args.komut == "olc":
        if args.arama:
            ayarlar.arama = True
        if args.model:
            ayarlar.model = args.model
        if args.tekrar:
            ayarlar.tekrar = args.tekrar
        butce = args.max_maliyet if args.max_maliyet is not None else ayarlar.max_maliyet_usd
        devam = _devam_bul(ayarlar) if args.devam else None
        tahmin = _tahmin(ayarlar, len(devam[1]) if devam else len(ayarlar.sorular) * ayarlar.tekrar)
        if args.dry_run:
            if devam:
                print(f"Yarım ölçüm #{devam[0]}: {len(devam[1])} eksik sorgu.")
            _tahmin_yazdir(tahmin, ayarlar)
            if butce is not None:
                print(
                    f"  Bütçe sınırı: {butce:.4f} $" + ("  ⚠ tahmin sınırı aşıyor" if tahmin.toplam_usd > butce else "")
                )
            print("Hiçbir API çağrısı yapılmadı (--dry-run).")
            return
        if tahmin.toplam_usd > ONAY_ESIGI_USD and not args.evet:
            if not _onay(f"Tahmini maliyet {tahmin.toplam_usd:.2f} $. Devam edilsin mi? [e/H] "):
                sys.exit("İptal edildi. Ayrıntı için: --dry-run")
        _env_yukle()
        from .providers.gemini import GeminiSaglayici

        saglayici = GeminiSaglayici(ayarlar.model, arama=ayarlar.arama)
        try:
            sonuc = _olc(
                ayarlar,
                saglayici,
                demo=False,
                bekleme=ayarlar.bekleme_saniye,
                butce_usd=butce,
                tahmini_sorgu_usd=tahmin.sorgu_basi_usd,
                devam=devam,
            )
        except KeyboardInterrupt:
            sys.exit(
                "\n■ Ölçüm durduruldu. O ana kadarki cevaplar kaydedildi; ölçüm 'yarım' olarak işaretlendi.\n"
                "  Kaldığı yerden sürdürmek için: --devam"
            )
        _rapor(ayarlar, demo=False, ac=args.ac, olcum_id=sonuc.olcum_id)
    elif args.komut == "trend":
        _trend(ayarlar, tum_olcumler=args.tum_olcumler, ac=args.ac)
    else:
        _rapor(ayarlar, demo=args.demo, ac=args.ac)


if __name__ == "__main__":
    main()
