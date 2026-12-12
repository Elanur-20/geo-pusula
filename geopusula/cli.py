"""Komut satırı arayüzü.

    geo-pusula demo                        # API anahtarsız deneme (sahte veri)
    geo-pusula init  markam.yaml           # açıklamalı yapılandırma şablonu oluştur
    geo-pusula olc   -c config/ornek.yaml  # gerçek ölçüm
    geo-pusula rapor -c config/ornek.yaml  # son ölçümden raporu yeniden üret
    geo-pusula trend -c config/ornek.yaml  # zaman içinde görünürlük
    geo-pusula sorular --kategori "koşu ayakkabısı"  # marka içermeyen soru önerileri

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
from .config import Ayarlar, SaglayiciAyari, YapilandirmaHatasi, config_ozeti, varsayilan_saglayici, yukle
from .cost import Tahmin, hesapla, tahmin_et, tahminleri_topla, tek_cevap_maliyeti, topla
from .kaynaklar import kaynak_analizi
from .providers import SAGLAYICI_ADLARI, olustur
from .report import csv_yaz, html_rapor, json_yaz, saglayici_parcalari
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


Is = tuple[str, str, int]  # (sağlayıcı, soru, tekrar_no)


def _tum_isler(ayarlar: Ayarlar) -> list[Is]:
    """Her soru, her tekrar için sırayla tüm sağlayıcılar (kesilirse sağlayıcılar dengeli kalır)."""
    return [
        (s.ad, soru, t) for soru in ayarlar.sorular for t in range(1, ayarlar.tekrar + 1) for s in ayarlar.saglayicilar
    ]


def _olcum_etiketi(ayarlar: Ayarlar) -> tuple[str, str]:
    """Ölçüm kaydındaki sağlayıcı ve model alanları; birden çok sağlayıcıda '+' ile birleştirilir."""
    return "+".join(s.ad for s in ayarlar.saglayicilar), "+".join(s.model for s in ayarlar.saglayicilar)


def _devam_bul(ayarlar: Ayarlar) -> tuple[int, list[Is]]:
    """Aynı config özetine sahip son yarım ölçümü ve eksik (sağlayıcı, soru, tekrar_no) işlerini bulur."""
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
        saglayici, model = _olcum_etiketi(ayarlar)
        if (olcum["saglayici"], olcum["model"], bool(olcum["arama"])) != (saglayici, model, ayarlar.arama):
            sys.exit(
                f"Yarım ölçüm #{olcum['id']} farklı ayarlarla başlamış (sağlayıcı: {olcum['saglayici']}, "
                f"model: {olcum['model']}, arama: {'açık' if olcum['arama'] else 'kapalı'}). Aynı ayarlarla devam edin."
            )
        cevaplanan = depo.cevaplanan(olcum["id"])
    finally:
        depo.kapat()
    return olcum["id"], [is_ for is_ in _tum_isler(ayarlar) if is_ not in cevaplanan]


def _olc(
    ayarlar: Ayarlar,
    istemciler: dict,
    demo: bool,
    bekleme: float,
    butce_usd: float | None = None,
    tahmini_sorgu_usd: float = 0.0,
    devam: tuple[int, list[Is]] | None = None,
) -> OlcumSonucu:
    """Soruları her sağlayıcıya sorar ve her cevabı hemen kaydeder.

    `istemciler`: sağlayıcı adı -> sor(soru) metodu olan nesne.
    `devam` verilirse (ölçüm no, eksik işler) yeni ölçüm açılmaz; yalnız eksikler sorulur.
    Bütçe verilirse bir sonraki sorgunun tahmini maliyeti sınırı aşacaksa ölçüm durur ve 'yarim' işaretlenir.
    Bütçe bu çalıştırmada harcanan tutara uygulanır.
    Ctrl+C ya da beklenmeyen bir hata da ölçümü 'yarim' bırakır (o ana kadarki cevaplar kayıtlıdır).
    """
    klasor = _klasor(ayarlar, demo)
    depo = Depo(klasor / "olcumler.db")
    modeller = {s.ad: ("demo" if demo else s.model) for s in ayarlar.saglayicilar}
    if devam:
        oid, isler = devam
        depo.durum_yaz(oid, "suruyor")
        print(f"→ Ölçüm #{oid} sürdürülüyor: {len(isler)} eksik sorgu.")
    else:
        saglayici, model = _olcum_etiketi(ayarlar)
        oid = depo.olcum_baslat(
            "demo" if demo else saglayici,
            "demo" if demo else model,
            ayarlar.arama,
            demo,
            proje=ayarlar.proje,
            config_ozet=config_ozeti(ayarlar),
        )
        isler = _tum_isler(ayarlar)
    toplam = len(isler)
    arama = "açık" if ayarlar.arama else "kapalı"
    carpan = f" × {len(ayarlar.saglayicilar)} sağlayıcı" if len(ayarlar.saglayicilar) > 1 else ""
    print(
        f"→ {toplam} sorgu yapılacak ({len(ayarlar.sorular)} soru × {ayarlar.tekrar} tekrar{carpan}). "
        f"Model: {', '.join(f'{s.ad}/{s.model}' if carpan else s.model for s in ayarlar.saglayicilar)}, "
        f"arama: {arama}"
    )
    if butce_usd is not None:
        print(f"  Bütçe sınırı: {butce_usd:.4f} $")
    yapilan, harcanan = 0, 0.0
    durum = "yarim"
    try:
        for ad, soru, t in isler:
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
            etiket = f"{ad}: " if carpan else ""
            print(f"  [{yapilan}/{toplam}] {etiket}{soru[:70]}")
            cevap = istemciler[ad].sor(soru)
            depo.cevap_ekle(oid, soru, t, cevap, saglayici=ad, model=modeller[ad])
            harcanan += tek_cevap_maliyeti(cevap, ayarlar.fiyat_bul(ad))
            if bekleme and yapilan < toplam:
                time.sleep(bekleme)
        durum = "tamam"
        return OlcumSonucu(klasor, oid, durum, yapilan, harcanan)
    finally:
        depo.durum_yaz(oid, durum)
        depo.kapat()


def _tahmin(ayarlar: Ayarlar, isler: list[Is]) -> tuple[Tahmin, list[tuple[SaglayiciAyari, Tahmin]]]:
    """Sağlayıcı başına tahmin: aynı model ve modla önceki ölçüm varsa onun ortalaması, yoksa config varsayılanı."""
    db = _klasor(ayarlar, demo=False) / "olcumler.db"
    depo = Depo(db) if db.exists() else None  # dry-run klasör ya da veritabanı oluşturmasın
    parcalar: list[tuple[SaglayiciAyari, Tahmin]] = []
    try:
        for s in ayarlar.saglayicilar:
            sayi = sum(1 for ad, _, _ in isler if ad == s.ad)
            onceki = depo.ortalama_kullanim(s.model, ayarlar.arama) if depo else None
            if onceki:
                oid, girdi, cikti, arama = onceki
                kaynak = f"aynı model ve modla yapılmış önceki ölçüm (#{oid}) ortalaması"
                if not ayarlar.arama:
                    arama = 0.0
            else:
                girdi, cikti = ayarlar.tahmini_girdi_token, ayarlar.tahmini_cikti_token
                arama = ayarlar.tahmini_arama if ayarlar.arama else 0.0
                kaynak = "yapılandırmadaki varsayılan değerler"
            parcalar.append((s, tahmin_et(sayi, girdi, cikti, arama, s.fiyat, kaynak)))
    finally:
        if depo:
            depo.kapat()
    kaynaklar = sorted({t.kaynak for _, t in parcalar})
    return tahminleri_topla([t for _, t in parcalar], "; ".join(kaynaklar)), parcalar


def _tahmin_yazdir(t: Tahmin, ayarlar: Ayarlar, parcalar: list[tuple[SaglayiciAyari, Tahmin]]) -> None:
    modeller = ", ".join(s.model for s in ayarlar.saglayicilar)
    print(f"Tahmini maliyet ({modeller}, arama {'açık' if ayarlar.arama else 'kapalı'})")
    tam = len(_tum_isler(ayarlar))
    aciklama = f"{len(ayarlar.sorular)} soru × {ayarlar.tekrar} tekrar"
    if len(ayarlar.saglayicilar) > 1:
        aciklama += f" × {len(ayarlar.saglayicilar)} sağlayıcı"
    if t.sorgu_sayisi != tam:
        aciklama = f"{tam} sorgunun eksik kalanı"
    print(f"  Sorgu sayısı          : {t.sorgu_sayisi} ({aciklama})")
    print(f"  Tahmini token         : {t.girdi_token:,} girdi / {t.cikti_token:,} çıktı".replace(",", "."))
    print(f"  Token maliyeti        : {t.token_usd:.4f} $")
    print(f"  Tahmini arama         : {t.arama_sayisi:.0f} → {t.arama_usd:.4f} $")
    print(f"  Toplam (kota hariç)   : {t.toplam_usd:.4f} $  (sorgu başı {t.sorgu_basi_usd:.5f} $)")
    kotalar = [f"{s.ad} {s.fiyat.aylik_ucretsiz_arama}" for s in ayarlar.saglayicilar if s.fiyat.aylik_ucretsiz_arama]
    if kotalar and ayarlar.arama:
        print(
            f"  Ücretsiz kota düşülünce: {t.ucretsiz_kotayla_usd:.4f} $  (aylık ücretsiz arama: {', '.join(kotalar)})"
        )
    if len(parcalar) > 1:
        print("  Sağlayıcılara göre:")
        for s, pt in parcalar:
            print(f"    {s.ad:<11}{s.model:<26}{pt.sorgu_sayisi:>4} sorgu  {pt.toplam_usd:.4f} $")
    print(f"  Dayanak: {t.kaynak}. Gerçek maliyet farklı olabilir.")


def _rapor(ayarlar: Ayarlar, demo: bool, ac: bool, olcum_id: int | None = None) -> Path:
    klasor = _klasor(ayarlar, demo)
    depo = Depo(klasor / "olcumler.db")
    olcum = depo.olcum(olcum_id) if olcum_id is not None else depo.son_olcum()
    if not olcum:
        sys.exit("Bu proje için kayıtlı ölçüm yok. Önce 'olc' komutunu çalıştırın.")
    kayitlar = depo.cevaplar(olcum["id"])
    depo.kapat()
    a = analiz_et(ayarlar, kayitlar)
    parcalar = saglayici_parcalari(ayarlar, kayitlar)
    m = topla([p.maliyet for p in parcalar], a.toplam_cevap) if parcalar else hesapla(a, ayarlar.fiyat)
    yol = klasor / "rapor.html"
    olcum["beklenen"] = len(_tum_isler(ayarlar))
    kaynak = kaynak_analizi(ayarlar, kayitlar) if olcum["arama"] else None
    html_rapor(ayarlar, a, m, olcum, yol, parcalar=parcalar, kaynak=kaynak)
    csv_yaz(a, klasor, parcalar=parcalar, kaynak=kaynak)
    json_yaz(ayarlar, a, m, olcum, klasor, parcalar=parcalar, kaynak=kaynak)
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


def _sorular(args) -> None:
    from .soru_onerici import marka_uyarilari, soru_oner, yaml_metni

    try:
        sorular = soru_oner(args.kategori, args.sayi)
    except ValueError as e:
        sys.exit(f"✗ {e}")
    uyarilar: list[str] = []
    if args.config:
        try:
            ayarlar = yukle(args.config)
        except (YapilandirmaHatasi, FileNotFoundError) as e:
            sys.exit(f"✗ Yapılandırma hatası: {e}")
        mevcut = {normallestir(x) for x in ayarlar.sorular}
        sorular = [x for x in sorular if normallestir(x) not in mevcut]
        uyarilar = marka_uyarilari(sorular, ayarlar.tum_markalar)
    for u in uyarilar:
        print(f"⚠ {u}", file=sys.stderr)
    metin = yaml_metni(args.kategori, sorular, uyarilar)
    if args.cikti:
        yol = Path(args.cikti)
        if yol.exists():
            sys.exit(f"✗ {yol} zaten var; üzerine yazılmadı.")
        yol.write_text(metin, encoding="utf-8")
        print(f"✓ {len(sorular)} soru önerisi yazıldı: {yol}")
    else:
        print(metin, end="")


def main(argv: list[str] | None = None) -> None:
    p = argparse.ArgumentParser(prog="geo-pusula", description="Yapay zekâ cevaplarında marka görünürlüğü ölçer.")
    p.add_argument("--version", action="version", version=f"GEO Pusula {__version__}")
    alt = p.add_subparsers(dest="komut", required=True)

    d = alt.add_parser("demo", help="API anahtarı olmadan sahte verilerle deneme")
    d.add_argument("-c", "--config", help="Verilmezse paketle gelen örnek yapılandırma kullanılır")
    d.add_argument("--ac", action="store_true", help="Raporu tarayıcıda aç")

    o = alt.add_parser("olc", help="Yapay zekâ API'leriyle gerçek ölçüm yap ve rapor üret")
    o.add_argument("-c", "--config", required=True)
    o.add_argument("--arama", action="store_true", help="Web aramasıyla cevapla (sağlayıcıya göre ücretli)")
    o.add_argument(
        "--saglayici",
        choices=SAGLAYICI_ADLARI,
        help="Yalnız bu sağlayıcıyla ölç (yapılandırmada yoksa varsayılan model ve fiyatla eklenir)",
    )
    o.add_argument("--model", help="Modeli geçersiz kıl (tek sağlayıcıyla ölçerken)")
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

    q = alt.add_parser("sorular", help="Kategori için marka adı içermeyen soru önerileri (API çağırmaz)")
    q.add_argument("--kategori", required=True, help="Ör. 'koşu ayakkabısı'")
    q.add_argument("--sayi", type=int, default=20, help="Önerilecek soru sayısı (varsayılan 20)")
    q.add_argument("-c", "--config", help="Verilirse marka adı denetimi yapılır ve mevcut sorular çıkarılır")
    q.add_argument("--cikti", help="YAML'ı ekrana değil bu dosyaya yaz")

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

    if args.komut == "sorular":
        _sorular(args)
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
        istemciler = {s.ad: DemoSaglayici(ayarlar, tohum=42 + i) for i, s in enumerate(ayarlar.saglayicilar)}
        _olc(ayarlar, istemciler, demo=True, bekleme=0)
        _rapor(ayarlar, demo=True, ac=args.ac)
    elif args.komut == "olc":
        if args.arama:
            ayarlar.arama = True
        if args.saglayici:
            secilen = [s for s in ayarlar.saglayicilar if s.ad == args.saglayici]
            ayarlar.saglayicilar = secilen or [varsayilan_saglayici(args.saglayici)]
        if args.model:
            if len(ayarlar.saglayicilar) > 1:
                p.error("--model birden çok sağlayıcıyla kullanılamaz; --saglayici ile birini seçin.")
            ayarlar.saglayicilar[0].model = args.model
        ayarlar.model, ayarlar.fiyat = ayarlar.saglayicilar[0].model, ayarlar.saglayicilar[0].fiyat
        if args.tekrar:
            ayarlar.tekrar = args.tekrar
        butce = args.max_maliyet if args.max_maliyet is not None else ayarlar.max_maliyet_usd
        devam = _devam_bul(ayarlar) if args.devam else None
        tahmin, tahmin_parcalari = _tahmin(ayarlar, devam[1] if devam else _tum_isler(ayarlar))
        if args.dry_run:
            if devam:
                print(f"Yarım ölçüm #{devam[0]}: {len(devam[1])} eksik sorgu.")
            _tahmin_yazdir(tahmin, ayarlar, tahmin_parcalari)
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
        istemciler = {s.ad: olustur(s.ad, s.model, ayarlar.arama) for s in ayarlar.saglayicilar}
        try:
            sonuc = _olc(
                ayarlar,
                istemciler,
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
