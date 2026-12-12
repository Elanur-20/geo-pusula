"""Zaman içinde görünürlük takibi: aynı soru setiyle yapılmış ölçümleri karşılaştırır."""

from __future__ import annotations

import csv
import html
from dataclasses import dataclass, field
from pathlib import Path

from . import __version__
from .analyzer import analiz_et
from .config import Ayarlar, config_ozeti
from .report import _CSS, ANA, RAKIP, _aralik, _tarih, _y
from .storage import Depo

# Seri anahtarı: (sağlayıcı, model, arama). Farklı anahtarlı ölçümler aynı çizgide birleştirilmez.
SeriAnahtari = tuple[str, str, bool]


@dataclass
class MarkaNoktasi:
    gorunurluk: float
    alt: float
    ust: float


@dataclass
class TrendNoktasi:
    olcum_id: int
    baslangic: str
    toplam_cevap: int
    markalar: dict[str, MarkaNoktasi]
    karsilastirilabilir: bool = True  # soru seti güncel config ile aynı mı


@dataclass
class Seri:
    anahtar: SeriAnahtari
    noktalar: list[TrendNoktasi] = field(default_factory=list)

    @property
    def etiket(self) -> str:
        saglayici, model, arama = self.anahtar
        return f"{saglayici} · {model} · arama {'açık' if arama else 'kapalı'}"


@dataclass
class Degisim:
    marka: str
    fark: float  # son ölçüm − bir önceki (oran, ör. 0.05 = 5 puan)
    anlamli: bool  # güven aralıkları çakışmıyorsa True


@dataclass
class TrendSonucu:
    seriler: list[Seri]
    haric_tutulan: int  # soru seti farklı olduğu için dışarıda bırakılan ölçüm sayısı
    uyarilar: list[str] = field(default_factory=list)


def _seri_kayitlari(depo: Depo, olcum: dict) -> dict[SeriAnahtari, list[dict]]:
    """Bir ölçümün cevaplarını seri anahtarına göre gruplar.

    Çoklu sağlayıcılı ölçümde her sağlayıcı (ve cevabı fiilen üreten model) ayrı seridir.
    """
    gruplar: dict[SeriAnahtari, list[dict]] = {}
    for k in depo.cevaplar(olcum["id"]):
        anahtar = (k["saglayici"], k["model"], bool(olcum["arama"]))
        gruplar.setdefault(anahtar, []).append(k)
    return gruplar


def trend_hesapla(ayarlar: Ayarlar, depo: Depo, tum_olcumler: bool = False) -> TrendSonucu:
    """Tamamlanmış (demo olmayan) ölçümlerden seri bazında görünürlük ve güven aralığı.

    Karşılaştırılabilirlik: config özeti aynı olan ölçümler. Özeti olmayan eski ölçümler, cevaplarındaki
    soru seti güncel config ile birebir aynıysa dahil edilir. `tum_olcumler` ise hepsi gösterilir.
    """
    ozet = config_ozeti(ayarlar)
    soru_seti = set(ayarlar.sorular)
    seriler: dict[SeriAnahtari, Seri] = {}
    haric = 0
    for olcum in depo.olcumler(durum="tamam"):
        if olcum["config_ozet"]:
            uyumlu = olcum["config_ozet"] == ozet
        else:
            uyumlu = depo.soru_kumesi(olcum["id"]) == soru_seti
        if not uyumlu and not tum_olcumler:
            haric += 1
            continue
        for anahtar, kayitlar in _seri_kayitlari(depo, olcum).items():
            if not kayitlar:
                continue
            a = analiz_et(ayarlar, kayitlar)
            nokta = TrendNoktasi(
                olcum_id=olcum["id"],
                baslangic=olcum["baslangic"],
                toplam_cevap=a.toplam_cevap,
                markalar={m.ad: MarkaNoktasi(m.gorunurluk, m.gorunurluk_alt, m.gorunurluk_ust) for m in a.markalar},
                karsilastirilabilir=uyumlu,
            )
            seriler.setdefault(anahtar, Seri(anahtar)).noktalar.append(nokta)

    sonuc = TrendSonucu(seriler=list(seriler.values()), haric_tutulan=haric)
    if haric:
        sonuc.uyarilar.append(
            f"Soru seti ya da markalar değişti: {haric} eski ölçüm karşılaştırılamaz ve gösterilmedi "
            "(yine de görmek için --tum-olcumler)."
        )
    if tum_olcumler and any(not n.karsilastirilabilir for s in sonuc.seriler for n in s.noktalar):
        sonuc.uyarilar.append(
            "--tum-olcumler: farklı soru setiyle yapılmış ölçümler de gösteriliyor (* ile işaretli); "
            "bunların değerleri doğrudan karşılaştırılamaz."
        )
    if len(sonuc.seriler) > 1:
        sonuc.uyarilar.append(
            "Farklı sağlayıcı, model ya da modla (arama açık/kapalı) yapılmış ölçümler ayrı seriler olarak "
            "gösterilir; aynı çizgide birleştirilmez."
        )
    return sonuc


def degisimler(seri: Seri) -> list[Degisim]:
    """Son iki ölçüm arasındaki fark. Güven aralıkları çakışıyorsa fark 'anlamlı değil' sayılır."""
    if len(seri.noktalar) < 2:
        return []
    onceki, son = seri.noktalar[-2], seri.noktalar[-1]
    sonuc = []
    for ad, s in son.markalar.items():
        o = onceki.markalar.get(ad)
        if o is None:
            continue
        cakisir = s.alt <= o.ust and o.alt <= s.ust
        sonuc.append(Degisim(ad, s.gorunurluk - o.gorunurluk, anlamli=not cakisir))
    return sonuc


# --- HTML ---


def _cizgi_svg(seri: Seri, ana: str, markalar: list[str]) -> str:
    """x: ölçüm sırası (tarih etiketli), y: görünürlük %0–100. Ölçülen marka vurgulu, güven aralığı bant."""
    gen, yuk, sol, sag, ust, alt = 760, 300, 48, 120, 16, 44
    cw, ch = gen - sol - sag, yuk - ust - alt
    n = len(seri.noktalar)

    def x(i: int) -> float:
        return sol + (cw / 2 if n == 1 else cw * i / (n - 1))

    def y(v: float) -> float:
        return ust + ch * (1 - v)

    p = [f'<svg viewBox="0 0 {gen} {yuk}" class="grafik" role="img" aria-label="Görünürlük trendi: {seri.etiket}">']
    for v in (0, 0.25, 0.5, 0.75, 1):
        p.append(f'<line x1="{sol}" y1="{y(v):.1f}" x2="{sol + cw}" y2="{y(v):.1f}" stroke="#EEF0F4"/>')
        p.append(f'<text x="{sol - 8}" y="{y(v) + 4:.1f}" text-anchor="end" class="eksen">{_y(v, 0)}</text>')
    for i, nk in enumerate(seri.noktalar):
        etiket = _tarih(nk.baslangic).split(" ")[0] + ("*" if not nk.karsilastirilabilir else "")
        p.append(f'<text x="{x(i):.1f}" y="{yuk - alt + 20}" text-anchor="middle" class="eksen">{etiket}</text>')

    # Ölçülen markanın güven aralığı bandı
    benim = [nk.markalar.get(ana) for nk in seri.noktalar]
    if all(benim):
        if n == 1:
            b = benim[0]
            p.append(
                f'<rect x="{x(0) - 10:.1f}" y="{y(b.ust):.1f}" width="20" height="{max(y(b.alt) - y(b.ust), 1):.1f}" '
                f'fill="{ANA}" opacity=".15"/>'
            )
        else:
            ust_kenar = " ".join(f"{x(i):.1f},{y(b.ust):.1f}" for i, b in enumerate(benim))
            alt_kenar = " ".join(f"{x(i):.1f},{y(b.alt):.1f}" for i, b in reversed(list(enumerate(benim))))
            p.append(f'<polygon points="{ust_kenar} {alt_kenar}" fill="{ANA}" opacity=".15"/>')

    # Önce rakipler (arkada), en son ölçülen marka (önde)
    sirali = [m for m in markalar if m != ana] + [ana]
    son_y: dict[str, float] = {}
    for ad in sirali:
        degerler = [(i, nk.markalar[ad]) for i, nk in enumerate(seri.noktalar) if ad in nk.markalar]
        if not degerler:
            continue
        vurgu = ad == ana
        renk, kalin = (ANA, 2.5) if vurgu else (RAKIP, 1.5)
        if len(degerler) > 1:
            noktalar = " ".join(f"{x(i):.1f},{y(d.gorunurluk):.1f}" for i, d in degerler)
            p.append(f'<polyline points="{noktalar}" fill="none" stroke="{renk}" stroke-width="{kalin}"/>')
        for i, d in degerler:
            ipucu = (
                f"{ad} · {_tarih(seri.noktalar[i].baslangic)}: {_y(d.gorunurluk)} "
                f"(%95 GA {_aralik(d.alt, d.ust)}) · {seri.noktalar[i].toplam_cevap} cevap"
            )
            p.append(
                f'<circle cx="{x(i):.1f}" cy="{y(d.gorunurluk):.1f}" r="{5 if vurgu else 4}" fill="{renk}" '
                f'stroke="#fff" stroke-width="2"><title>{html.escape(ipucu)}</title></circle>'
            )
        son_y[ad] = y(degerler[-1][1].gorunurluk)

    # Çizgi sonu etiketleri; çakışmasın diye en az 14 px aralıkla kaydırılır.
    etiketler = sorted(son_y.items(), key=lambda kv: kv[1])
    onceki = -1e9
    for ad, yy in etiketler:
        yy = max(yy, onceki + 14)
        onceki = yy
        sinif = "et vurgu" if ad == ana else "et"
        p.append(f'<text x="{sol + cw + 10}" y="{yy + 4:.1f}" class="{sinif}">{html.escape(ad)}</text>')
    p.append("</svg>")
    return "".join(p)


def _tablo(seri: Seri, ana: str, markalar: list[str]) -> str:
    bas = "".join(f"<th>{html.escape(m)}</th>" for m in markalar)
    satirlar = []
    for nk in seri.noktalar:
        hucreler = []
        for m in markalar:
            d = nk.markalar.get(m)
            hucreler.append(
                f"<td>{_y(d.gorunurluk)}<br><span class='not'>{_aralik(d.alt, d.ust)}</span></td>"
                if d
                else "<td>—</td>"
            )
        isaret = "" if nk.karsilastirilabilir else "*"
        satirlar.append(
            f"<tr><td>#{nk.olcum_id}{isaret} · {_tarih(nk.baslangic)}<br><span class='not'>{nk.toplam_cevap} cevap"
            f"</span></td>{''.join(hucreler)}</tr>"
        )
    degisim = {d.marka: d for d in degisimler(seri)}
    if degisim:
        hucreler = []
        for m in markalar:
            d = degisim.get(m)
            if d is None:
                hucreler.append("<td>—</td>")
                continue
            puan = f"{d.fark * 100:+.1f}".replace(".", ",") + " puan"
            etiket = "anlamlı" if d.anlamli else "anlamlı değil"
            hucreler.append(f"<td><b>{puan}</b><br><span class='not'>{etiket}</span></td>")
        satirlar.append(f"<tr class='degisim'><td><b>Değişim</b> (son iki ölçüm)</td>{''.join(hucreler)}</tr>")
    return f"<table><tr><th>Ölçüm</th>{bas}</tr>{''.join(satirlar)}</table>"


def trend_html(ayarlar: Ayarlar, sonuc: TrendSonucu, yol: Path) -> None:
    ana = ayarlar.marka.ad
    markalar = [m.ad for m in ayarlar.tum_markalar]
    uyarilar = "".join(f"<div class='demo'>⚠ {html.escape(u)}</div>" for u in sonuc.uyarilar)
    if not sonuc.seriler:
        govde = (
            "<section><p>Karşılaştırılabilir tamamlanmış ölçüm yok. "
            "Önce <code>geo-pusula olc</code> çalıştırın.</p></section>"
        )
    else:
        govde = "".join(
            f"<section><h2>{html.escape(s.etiket)}</h2>"
            f"<p class='not'>{len(s.noktalar)} ölçüm. {html.escape(ana)} vurgulu; açık bant %95 güven aralığıdır. "
            "Noktaların üzerine gelince ayrıntı görünür.</p>"
            f"{_cizgi_svg(s, ana, markalar)}{_tablo(s, ana, markalar)}</section>"
            for s in sonuc.seriler
        )
    sayfa = f"""<!DOCTYPE html><html lang="tr"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>GEO Pusula — Trend — {html.escape(ayarlar.proje)}</title>
<style>
{_CSS}
.eksen {{ font-size:12px; fill:#667085 }} .et.vurgu {{ font-weight:700 }}
tr.degisim td {{ background:#F6F7FB }} main > .demo:first-child {{ margin-top:0 }}
</style></head><body>
<header><h1>GEO Pusula · Trend · {html.escape(ayarlar.proje)}</h1>
<p>Zaman içinde görünürlük · {len(ayarlar.sorular)} soru · ölçülen marka: {html.escape(ana)}</p></header>
<main>
{uyarilar}
{govde}
<section><h2>Nasıl okunur?</h2><ul class="not">
<li>Yalnız aynı soru setiyle yapılmış, tamamlanmış ölçümler karşılaştırılır.</li>
<li>Farklı sağlayıcı, model ya da mod (arama açık/kapalı) ayrı seridir; aynı çizgide birleştirilmez.</li>
<li>"Değişim" son iki ölçümün farkıdır. İki ölçümün %95 güven aralıkları çakışıyorsa fark
"anlamlı değil" olarak işaretlenir (temkinli bir kuraldır).</li>
</ul></section>
</main><footer>GEO Pusula {__version__} ile üretildi</footer></body></html>"""
    yol.write_text(sayfa, encoding="utf-8")


def trend_csv(ayarlar: Ayarlar, sonuc: TrendSonucu, yol: Path) -> None:
    with open(yol, "w", newline="", encoding="utf-8-sig") as f:
        w = csv.writer(f, delimiter=";")
        w.writerow(["saglayici", "model", "arama", "olcum_id", "baslangic", "marka", "gorunurluk", "alt", "ust"])
        for s in sonuc.seriler:
            for nk in s.noktalar:
                for ad, d in nk.markalar.items():
                    w.writerow(
                        [*s.anahtar[:2], int(s.anahtar[2]), nk.olcum_id, nk.baslangic, ad]
                        + [f"{d.gorunurluk:.4f}", f"{d.alt:.4f}", f"{d.ust:.4f}"]
                    )
