"""Tek dosyalık, internet bağlantısı gerektirmeyen HTML rapor ve CSV çıktıları üretir."""

from __future__ import annotations

import csv
import html
import json
from dataclasses import asdict, dataclass
from pathlib import Path

from . import __version__
from .analyzer import Analiz, analiz_et, gecis_konumlari
from .config import Ayarlar
from .cost import Maliyet, hesapla
from .kaynaklar import TUR_ADI, KaynakAnalizi

ANA = "#6C3BF5"
RAKIP = "#9AA4B2"
HATA = "#1d1d2b"  # güven aralığı çizgisi

_CSS = """:root { --ana:__ANA__; --koyu:#1d1d2b; --gri:#667085; }
* { box-sizing:border-box }
body { margin:0; font-family: "Segoe UI", system-ui, sans-serif; color:var(--koyu); background:#F6F7FB }
header { background: linear-gradient(120deg,#6C3BF5,#2E9BFF); color:#fff; padding:36px 48px }
header h1 { margin:0 0 6px; font-size:28px } header p { margin:0; opacity:.9 }
main { max-width:1100px; margin:0 auto; padding:28px 24px 60px }
.kartlar { display:grid; grid-template-columns:repeat(auto-fit,minmax(200px,1fr)); gap:16px; margin:-50px 0 24px }
.kart { background:#fff; border-radius:14px; padding:18px 20px; box-shadow:0 6px 20px rgba(30,30,60,.08) }
.kart .b { font-size:13px; color:var(--gri) } .kart .d { font-size:30px; font-weight:700; margin-top:4px }
.kart .d.ana { color:var(--ana) } .kart .ga { font-size:14px; font-weight:600; color:var(--gri) }
section { background:#fff; border-radius:14px; padding:22px 26px; margin-bottom:20px;
  box-shadow:0 2px 10px rgba(30,30,60,.05) }
h2 { margin:0 0 14px; font-size:19px } .not { color:var(--gri); font-size:13px }
h3 { margin:18px 0 8px; font-size:15px } ul.icgoru { margin:0 0 8px; padding-left:20px; line-height:1.6 }
table { width:100%; border-collapse:collapse; font-size:14px }
th,td { padding:8px 10px; border-bottom:1px solid #EEF0F4; text-align:center }
th { background:#F3F0FF; font-weight:600 } td.soru, th:first-child, td:first-child { text-align:left }
tr.ben td { background:#F3F0FF; font-weight:600 }
.grafik { width:100%; height:auto } .et { font-size:13px; fill:#1d1d2b }
.deger { font-size:13px; fill:#475467; font-weight:600 }
.demo { background:#FFF4D6; border:2px solid #F5B400; color:#7A5200; padding:14px 18px; border-radius:12px;
  font-weight:600; margin-bottom:18px }
details { margin:6px 0 }
pre { white-space:pre-wrap; background:#F6F7FB; padding:12px; border-radius:8px; font-size:13px }
.iki { display:grid; grid-template-columns:1fr 1fr; gap:20px }
@media (max-width:800px) { .iki { grid-template-columns:1fr } }
footer { text-align:center; color:var(--gri); font-size:12px; padding:20px }
.kunye { display:grid; grid-template-columns:repeat(auto-fit,minmax(150px,1fr)); gap:10px 18px; margin:0 }
.kunye dt { font-size:12px; color:var(--gri) } .kunye dd { margin:2px 0 0; font-weight:600; font-size:14px }
mark { background:#E4E7EC; color:inherit; padding:0 2px; border-radius:3px }
mark.ben { background:#E2D8FF; outline:1px solid var(--ana) }
@media print {
  body { background:#fff; color:#000 }
  header { background:none; color:#000; border-bottom:2px solid #000; padding:12px 0 }
  main { max-width:none; padding:12px 0 }
  .kartlar { margin:12px 0 }
  .kart, section { box-shadow:none; border:1px solid #999; break-inside:avoid }
  .kart .d.ana, .kart .ga { color:#000 }
  td.isi { background:none !important; color:#000 !important }
  td.isi.yuksek { font-weight:700; text-decoration:underline }
  .demo { background:none; border:2px solid #000; color:#000 }
  mark, mark.ben { background:none; outline:none; text-decoration:underline; font-weight:700 }
  details > pre { display:block }
}
""".replace("__ANA__", ANA)


def _y(x: float, d: int = 1) -> str:
    return f"%{x * 100:.{d}f}".replace(".", ",")


def _bar_svg(
    etiketler: list[str],
    degerler: list[float],
    vurgu: str,
    yuzde: bool = True,
    gen: int = 560,
    araliklar: list[tuple[float, float]] | None = None,
) -> str:
    """Yatay çubuk grafik. `araliklar` verilirse her çubuğa güven aralığı (hata çizgisi) çizilir."""
    satir_h, sol = 34, 130
    h = satir_h * len(etiketler) + 10
    enb = max(degerler + [1e-9])
    parcalar = [f'<svg viewBox="0 0 {sol + gen + 70} {h}" class="grafik" role="img">']
    for i, (e, v) in enumerate(zip(etiketler, degerler, strict=True)):
        y = 6 + i * satir_h
        w = gen * (v / enb if not yuzde else v)
        renk = ANA if e == vurgu else RAKIP
        parcalar.append(f'<text x="{sol - 10}" y="{y + 19}" text-anchor="end" class="et">{html.escape(e)}</text>')
        parcalar.append(f'<rect x="{sol}" y="{y + 4}" width="{gen}" height="22" rx="5" fill="#EEF0F4"/>')
        parcalar.append(f'<rect x="{sol}" y="{y + 4}" width="{max(w, 2):.1f}" height="22" rx="5" fill="{renk}"/>')
        etiket = _y(v) if yuzde else f"{v:.2f}".replace(".", ",")
        etiket_x = sol + max(w, 2) + 8
        if araliklar:
            alt, ust = araliklar[i]
            x1, x2, yo = sol + gen * alt, sol + gen * ust, y + 15
            parcalar.append(
                f'<g class="hata" stroke="{HATA}" stroke-width="1.5">'
                f'<line x1="{x1:.1f}" y1="{yo}" x2="{x2:.1f}" y2="{yo}"/>'
                f'<line x1="{x1:.1f}" y1="{yo - 6}" x2="{x1:.1f}" y2="{yo + 6}"/>'
                f'<line x1="{x2:.1f}" y1="{yo - 6}" x2="{x2:.1f}" y2="{yo + 6}"/></g>'
            )
            etiket_x = max(etiket_x, x2 + 8)
        parcalar.append(f'<text x="{etiket_x:.1f}" y="{y + 20}" class="deger">{etiket}</text>')
    parcalar.append("</svg>")
    return "".join(parcalar)


def _aralik(alt: float, ust: float, d: int = 1) -> str:
    """Güven aralığı metni: %5,3–29,7"""
    return f"{_y(alt, d)}–{_y(ust, d)[1:]}"


def _sayi(x: float, d: int = 0) -> str:
    """Türkçe sayı biçimi: 1.234,56"""
    return f"{x:,.{d}f}".replace(",", "_").replace(".", ",").replace("_", ".")


def _tarih(iso: str) -> str:
    from datetime import datetime

    try:
        return datetime.fromisoformat(iso).strftime("%d.%m.%Y %H:%M")
    except ValueError:
        return iso


def _isi(v: float) -> str:
    # 0 -> açık gri, 1 -> ana renk
    a = 0.08 + 0.85 * v
    return f"background: rgba(108,59,245,{a:.2f}); color: {'#fff' if v > 0.5 else '#1d1d2b'}"


def vurgula(metin: str, ayarlar: Ayarlar) -> str:
    """Cevap metnini HTML'e çevirir; marka geçişlerini <mark> ile, ölçülen markayı ayrı sınıfla vurgular."""
    araliklar = []
    for m in ayarlar.tum_markalar:
        sinif = "ben" if m.ad == ayarlar.marka.ad else ""
        araliklar += [(b, s, sinif, m.ad) for b, s in gecis_konumlari(metin, m)]
    araliklar.sort(key=lambda x: (x[0], -(x[1] - x[0])))
    parcalar, konum = [], 0
    for bas, son, sinif, ad in araliklar:
        if bas < konum:  # çakışan geçiş (ör. takma ad içinde marka adı): ilki yeterli
            continue
        parcalar.append(html.escape(metin[konum:bas]))
        sinif_attr = f' class="{sinif}"' if sinif else ""
        parcalar.append(f'<mark{sinif_attr} title="{html.escape(ad)}">{html.escape(metin[bas:son])}</mark>')
        konum = son
    parcalar.append(html.escape(metin[konum:]))
    return "".join(parcalar)


@dataclass
class SaglayiciParcasi:
    """Bir sağlayıcının cevaplarından ayrı analiz ve kendi fiyatıyla maliyet."""

    ad: str
    model: str
    analiz: Analiz
    maliyet: Maliyet


def saglayici_parcalari(ayarlar: Ayarlar, kayitlar: list[dict]) -> list[SaglayiciParcasi]:
    """Kayıtları sağlayıcıya göre ayırır (ilk görülme sırasıyla)."""
    gruplar: dict[str, list[dict]] = {}
    for k in kayitlar:
        gruplar.setdefault(k.get("saglayici") or "?", []).append(k)
    parcalar = []
    for ad, grup in gruplar.items():
        modeller = list(dict.fromkeys(k.get("model") or "?" for k in grup))
        a = analiz_et(ayarlar, grup)
        parcalar.append(SaglayiciParcasi(ad, ", ".join(modeller), a, hesapla(a, ayarlar.fiyat_bul(ad))))
    return parcalar


def _saglayici_bolumu(ayarlar: Ayarlar, a: Analiz, parcalar: list[SaglayiciParcasi]) -> str:
    """Birden çok sağlayıcı varsa: marka × sağlayıcı görünürlük ısı haritası ve sağlayıcıya göre maliyet."""
    if len(parcalar) < 2:
        return ""
    ana = ayarlar.marka.ad
    bas = "".join(f"<th>{html.escape(p.ad)}<br><span class='not'>{html.escape(p.model)}</span></th>" for p in parcalar)
    satirlar = []
    for x in sorted(a.markalar, key=lambda m: m.gorunurluk, reverse=True):
        hucreler = []
        for p in parcalar:
            m = next(y for y in p.analiz.markalar if y.ad == x.ad)
            ipucu = f"{x.ad} · {p.ad}: {_y(m.gorunurluk)} (%95 GA {_aralik(m.gorunurluk_alt, m.gorunurluk_ust)})"
            hucreler.append(
                f"<td class='isi{' yuksek' if m.gorunurluk > 0.5 else ''}' style='{_isi(m.gorunurluk)}' "
                f"title='{html.escape(ipucu)}'>{_y(m.gorunurluk, 0)}</td>"
            )
        satirlar.append(
            f"<tr class='{'ben' if x.ad == ana else ''}'><td>{html.escape(x.ad)}</td>{''.join(hucreler)}"
            f"<td><b>{_y(x.gorunurluk, 0)}</b></td></tr>"
        )
    maliyet = "".join(
        f"<tr><td>{html.escape(p.ad)}</td><td>{html.escape(p.model)}</td><td>{p.analiz.toplam_cevap}</td>"
        f"<td>{_sayi(p.analiz.girdi_token)} / {_sayi(p.analiz.cikti_token)}</td><td>{p.analiz.arama_sorgusu}</td>"
        f"<td>{_sayi(p.maliyet.toplam_usd, 4)} $</td><td>{_sayi(p.maliyet.sorgu_basi_usd, 5)} $</td></tr>"
        for p in parcalar
    )
    return f"""<section><h2>Sağlayıcılara göre görünürlük</h2>
<p class="not">Her hücre, o sağlayıcının cevaplarının yüzde kaçında markanın geçtiğini gösterir.
Sağlayıcı başına {len(ayarlar.sorular)} soru × {ayarlar.tekrar} tekrar; "Tümü" bütün cevapların birleşimidir.
Hücrelerin üzerine gelince güven aralığı görünür.</p>
<table><tr><th>Marka</th>{bas}<th>Tümü</th></tr>{"".join(satirlar)}</table></section>
<section><h2>Sağlayıcılara göre maliyet</h2>
<table><tr><th>Sağlayıcı</th><th>Model</th><th>Cevap</th><th>Girdi / çıktı token</th><th>Arama</th>
<th>Toplam</th><th>Sorgu başı</th></tr>{maliyet}</table>
<p class="not">Her sağlayıcı kendi fiyatıyla (ücretli katman, ücretsiz kota düşülmeden) hesaplanmıştır.</p></section>"""


def _alan_tablosu(satirlar) -> str:
    return "".join(
        f"<tr class='{'ben' if x.tur == 'marka_sitesi' else ''}'><td>{html.escape(x.alan_adi)}</td>"
        f"<td>{html.escape(TUR_ADI[x.tur])}{' · ' + html.escape(x.marka) if x.marka else ''}</td>"
        f"<td>{x.cevap_sayisi}</td><td>{_y(x.oran)}</td><td>{x.soru_sayisi}</td></tr>"
        for x in satirlar
    )


def _kaynak_bolumu(ayarlar: Ayarlar, k: KaynakAnalizi | None, arama: bool) -> str:
    """Kaynak analizi bölümü. Model bilgisi modunda yalnız açıklama notu gösterilir."""
    if not arama or k is None:
        return (
            "<section><h2>Kaynak analizi</h2><p class='not'>Bu ölçüm model bilgisi modunda (arama kapalı) yapıldı; "
            "asistanlar bu modda kaynak göstermez. Hangi sitelere dayandıklarını görmek için "
            "<code>geo-pusula olc -c &lt;config&gt; --arama</code> ile ölçün.</p></section>"
        )
    icgoru = "".join(f"<li>{html.escape(x)}</li>" for x in k.icgoruler)
    if not k.alanlar:
        return f"<section><h2>Kaynak analizi</h2><ul class='icgoru'>{icgoru}</ul></section>"
    toplam = sum(k.tur_dagilimi.values()) or 1
    tur_satir = "".join(
        f"<tr><td>{html.escape(TUR_ADI[t])}</td><td>{n}</td><td>{_y(n / toplam)}</td></tr>"
        for t, n in k.tur_dagilimi.items()
    )
    marka_satir = "".join(
        f"<tr class='{'ben' if m.marka == ayarlar.marka.ad else ''}'><td>{html.escape(m.marka)}</td>"
        f"<td>{html.escape(m.alan_adi or 'tanımlı değil')}</td>"
        + (
            f"<td>{m.cevap_sayisi}</td><td>{_y(m.oran)}</td><td>{m.anilip_kaynak} / {m.anildigi_cevap}</td>"
            if m.alan_adi
            else "<td>—</td><td>—</td><td>—</td>"
        )
        + "</tr>"
        for m in k.marka_kaynaklari
    )
    bas = "<tr><th>Alan adı</th><th>Tür</th><th>Cevap</th><th>Cevapların</th><th>Soru</th></tr>"
    ilk, kalan = k.alanlar[:15], k.alanlar[15:]
    tumu = (
        f"<details><summary>Tüm siteler ({len(k.alanlar)})</summary><table>{bas}{_alan_tablosu(kalan)}</table>"
        "</details>"
        if kalan
        else ""
    )
    return f"""<section><h2>Kaynak analizi</h2>
<p class="not">Aramalı modda asistanların kaynak gösterdiği siteler. Bir site aynı cevapta birden çok kez
gösterilse de bir kez sayılır. {k.kaynakli_cevap}/{k.toplam_cevap} cevapta en az bir kaynak var.</p>
<ul class="icgoru">{icgoru}</ul>
<div class="iki"><div><h3>Site türüne göre</h3>
<table><tr><th>Tür</th><th>Kaynak gösterilme</th><th>Pay</th></tr>{tur_satir}</table></div>
<div><h3>Markaların siteleri</h3>
<table><tr><th>Marka</th><th>Alan adı</th><th>Cevap</th><th>Cevapların</th><th>Anıldığında kaynak</th></tr>
{marka_satir}</table>
<p class="not">"Anıldığında kaynak": markanın adının geçtiği cevaplardan kaçında kendi sitesi de kaynaktı.</p>
</div></div>
<h3>En çok kaynak gösterilen siteler</h3>
<table>{bas}{_alan_tablosu(ilk)}</table>{tumu}</section>"""


def _kunye(ayarlar: Ayarlar, a: Analiz, olcum: dict) -> list[tuple[str, str]]:
    """Kim, ne zaman, neyle ölçtü: rapor ve JSON için ortak künye."""
    return [
        ("Sağlayıcı", str(olcum.get("saglayici", "—"))),
        ("Model", str(olcum.get("model", "—"))),
        ("Mod", "Arama açık" if olcum.get("arama") else "Arama kapalı (model bilgisi)"),
        ("Tarih-saat", _tarih(olcum.get("baslangic", ""))),
        ("Soru × tekrar", f"{len(ayarlar.sorular)} × {ayarlar.tekrar}"),
        ("Toplam cevap", str(a.toplam_cevap)),
        ("GEO Pusula sürümü", olcum.get("surum") or "bilinmiyor (eski ölçüm)"),
    ]


def _kunye_html(ayarlar: Ayarlar, a: Analiz, olcum: dict) -> str:
    satirlar = "".join(
        f"<div><dt>{html.escape(k)}</dt><dd>{html.escape(v)}</dd></div>" for k, v in _kunye(ayarlar, a, olcum)
    )
    return f'<dl class="kunye">{satirlar}</dl>'


def json_yaz(
    ayarlar: Ayarlar,
    a: Analiz,
    m: Maliyet,
    olcum: dict,
    klasor: Path,
    parcalar: list[SaglayiciParcasi] | None = None,
    kaynak: KaynakAnalizi | None = None,
) -> Path:
    """Tüm metrikleri ve güven aralıklarını analiz.json olarak yazar (trend ve başka araçlar için)."""
    veri = {
        "geo_pusula_surumu": __version__,
        "olcum": {
            "id": olcum.get("id"),
            "proje": ayarlar.proje,
            "saglayici": olcum.get("saglayici"),
            "model": olcum.get("model"),
            "arama": bool(olcum.get("arama")),
            "demo": bool(olcum.get("demo")),
            "baslangic": olcum.get("baslangic"),
            "durum": olcum.get("durum", "tamam"),
            "olcum_surumu": olcum.get("surum"),
            "config_ozet": olcum.get("config_ozet"),
            "soru_sayisi": len(ayarlar.sorular),
            "tekrar": ayarlar.tekrar,
            "beklenen_cevap": olcum.get("beklenen"),
        },
        "olculen_marka": ayarlar.marka.ad,
        "guven_duzeyi": 0.95,
        "toplam_cevap": a.toplam_cevap,
        "hic_marka_yok": a.hic_marka_yok,
        "markalar": [asdict(x) for x in a.markalar],
        "soru_matrisi": a.soru_matrisi,
        "kaynak_alanlari": [{"alan_adi": d, "cevap_sayisi": n} for d, n in a.kaynak_alanlari],
        "kullanim": {
            "girdi_token": a.girdi_token,
            "cikti_token": a.cikti_token,
            "arama_sorgusu": a.arama_sorgusu,
            "ort_sure_ms": a.ort_sure_ms,
        },
        "maliyet_usd": asdict(m),
        "kaynak_analizi": asdict(kaynak) if kaynak and olcum.get("arama") else None,
        "saglayicilar": [
            {
                "ad": p.ad,
                "model": p.model,
                "toplam_cevap": p.analiz.toplam_cevap,
                "markalar": [asdict(x) for x in p.analiz.markalar],
                "maliyet_usd": asdict(p.maliyet),
            }
            for p in parcalar or []
        ],
    }
    yol = klasor / "analiz.json"
    yol.write_text(json.dumps(veri, ensure_ascii=False, indent=2), encoding="utf-8")
    return yol


def html_rapor(
    ayarlar: Ayarlar,
    a: Analiz,
    m: Maliyet,
    olcum: dict,
    yol: Path,
    parcalar: list[SaglayiciParcasi] | None = None,
    kaynak: KaynakAnalizi | None = None,
) -> None:
    ana = ayarlar.marka.ad
    sirali = sorted(a.markalar, key=lambda x: x.gorunurluk, reverse=True)
    benim = next(x for x in a.markalar if x.ad == ana)
    sira_metni = f"{benim.ortalama_sira:.1f}".replace(".", ",") if benim.ortalama_sira else "—"
    demo = bool(olcum.get("demo"))
    yalniz_gemini = {p.ad for p in parcalar or []} <= {"gemini", "demo"}
    arama_adi = "Google arama" if yalniz_gemini else "Web arama"
    mod = f"{arama_adi}lı (güncel web)" if olcum["arama"] else "Model bilgisi (arama kapalı)"
    kotalar = sum(s.fiyat.aylik_ucretsiz_arama for s in ayarlar.saglayicilar)

    matris_bas = "".join(f"<th>{html.escape(x.ad)}</th>" for x in a.markalar)
    matris_satir = "".join(
        f"<tr><td class='soru'>{html.escape(s)}</td>"
        + "".join(
            f"<td class='isi{' yuksek' if v > 0.5 else ''}' style='{_isi(v)}' "
            f"title='{html.escape(s)}: {_y(v, 0)}'>{_y(v, 0)}</td>"
            for v in d.values()
        )
        + "</tr>"
        for s, d in a.soru_matrisi.items()
    )

    def _sira(x) -> str:
        return f"{x.ortalama_sira:.1f}".replace(".", ",") if x.ortalama_sira else "—"

    marka_satir = "".join(
        f"<tr class='{'ben' if x.ad == ana else ''}'><td>{html.escape(x.ad)}</td><td>{_y(x.gorunurluk)}</td>"
        f"<td>{_aralik(x.gorunurluk_alt, x.gorunurluk_ust)}</td>"
        f"<td>{_sira(x)}</td><td>{_y(x.ilk_sirada)}</td>"
        f"<td>{_y(x.ses_payi)}</td><td>{x.gecis_sayisi}</td>"
        f"<td>{x.kaynak_gosterilme if olcum['arama'] else '—'}</td></tr>"
        for x in sirali
    )
    gor_grafik = _bar_svg(
        [x.ad for x in sirali],
        [x.gorunurluk for x in sirali],
        ana,
        araliklar=[(x.gorunurluk_alt, x.gorunurluk_ust) for x in sirali],
    )
    ses_sirali = sorted(a.markalar, key=lambda x: x.ses_payi, reverse=True)
    ilk_sirali = sorted(a.markalar, key=lambda x: x.ilk_sirada, reverse=True)
    ses_grafik = _bar_svg([x.ad for x in ses_sirali], [x.ses_payi for x in ses_sirali], ana, gen=260)
    ilk_grafik = _bar_svg([x.ad for x in ilk_sirali], [x.ilk_sirada for x in ilk_sirali], ana, gen=260)
    kunye = f"Yapay zekâ cevaplarında marka görünürlüğü · {_tarih(olcum['baslangic'])} · {html.escape(olcum['model'])}"
    kunye_tablo = _kunye_html(ayarlar, a, olcum)
    ornek = "".join(
        f"<details><summary>{html.escape(o['soru'])}</summary><pre>{vurgula(o['metin'], ayarlar)}</pre></details>"
        for o in a.ornek_cevaplar
    )
    uyari = (
        (
            "<div class='demo'>⚠ DEMO VERİSİ — Bu rapor sahte cevaplarla üretilmiştir. Sonuçlar gerçek değildir, "
            "hiçbir yerde ölçüm sonucu olarak kullanılamaz.</div>"
        )
        if demo
        else ""
    )
    if olcum.get("durum", "tamam") != "tamam":
        beklenen = olcum.get("beklenen") or a.toplam_cevap
        uyari += (
            f"<div class='demo yarim'>⚠ Bu ölçüm tamamlanmadı: {a.toplam_cevap}/{beklenen} cevap. "
            "Sonuçlar eksik veriye dayanır; tamamlamak için "
            "<code>geo-pusula olc -c &lt;config&gt; --devam</code>.</div>"
        )

    sayfa = f"""<!DOCTYPE html><html lang="tr"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>GEO Pusula — {html.escape(ayarlar.proje)}</title>
<style>
{_CSS}</style></head><body>
<header><h1>GEO Pusula · {html.escape(ayarlar.proje)}</h1>
<p>{kunye} · {mod}</p></header>
<main>
<div class="kartlar">
  <div class="kart"><div class="b">{html.escape(ana)} görünürlüğü</div>
<div class="d ana">{_y(benim.gorunurluk)}
<span class="ga">({_aralik(benim.gorunurluk_alt, benim.gorunurluk_ust)})</span></div></div>
  <div class="kart"><div class="b">Ortalama sıra (anıldığında)</div><div class="d">{sira_metni}</div></div>
  <div class="kart"><div class="b">Ses payı</div><div class="d">{_y(benim.ses_payi)}</div></div>
  <div class="kart"><div class="b">Toplam cevap</div><div class="d">{a.toplam_cevap}</div></div>
</div>
{uyari}
<section><h2>Ölçüm künyesi</h2>{kunye_tablo}</section>
<section><h2>Marka görünürlüğü</h2>
<p class="not">Markanın en az bir kez anıldığı cevapların oranı.
{len(ayarlar.sorular)} soru × {ayarlar.tekrar} tekrar.</p>
{gor_grafik}
<p class="not">Çizgiler %95 güven aralığını gösterir.</p></section>
{_saglayici_bolumu(ayarlar, a, parcalar or [])}
<div class="iki">
<section><h2>Ses payı</h2><p class="not">Tüm marka anılmaları içindeki pay.</p>
{ses_grafik}</section>
<section><h2>İlk sırada anılma</h2><p class="not">Cevapta ilk sayılan marka olma oranı.</p>
{ilk_grafik}</section>
</div>
<section><h2>Özet tablo</h2>
<table><tr><th>Marka</th><th>Görünürlük</th><th>%95 güven aralığı</th><th>Ort. sıra</th>
<th>İlk sırada</th><th>Ses payı</th><th>Geçiş</th>
<th>Sitesi kaynak gösterildi</th></tr>{marka_satir}</table>
<p class="not">Hiçbir markanın geçmediği cevap sayısı: {a.hic_marka_yok}</p></section>
<section><h2>Soru bazında görünürlük</h2>
<p class="not">Her hücre, o soruya verilen cevapların yüzde kaçında markanın geçtiğini gösterir.</p>
<table><tr><th>Soru</th>{matris_bas}</tr>{matris_satir}</table></section>
{_kaynak_bolumu(ayarlar, kaynak, bool(olcum["arama"]))}
<section><h2>Maliyet ve kullanım</h2><table>
<tr><td>Girdi / çıktı token</td><td>{_sayi(a.girdi_token)} / {_sayi(a.cikti_token)}</td></tr>
<tr><td>{arama_adi} sorgusu (faturalı)</td><td>{a.arama_sorgusu}</td></tr>
<tr><td>Ortalama cevap süresi</td><td>{_sayi(a.ort_sure_ms / 1000, 1)} sn</td></tr>
<tr><td>Token maliyeti (ücretli katman fiyatıyla)</td><td>{_sayi(m.token_usd, 4)} $</td></tr>
<tr><td>Arama maliyeti (kota düşülmeden)</td><td>{_sayi(m.arama_usd, 4)} $</td></tr>
<tr><td><b>Sorgu başına maliyet</b></td><td><b>{_sayi(m.sorgu_basi_usd, 5)} $</b></td></tr>
<tr><td>Aylık {_sayi(kotalar)} ücretsiz arama düşülünce toplam</td>
<td>{_sayi(m.ucretsiz_aramayla_usd, 4)} $</td></tr>
</table><p class="not">Ücretsiz katmanda (arama kapalı) token ücreti alınmaz;
tablo ücretli katman fiyatlarıyla hesaplanmıştır.</p></section>
<section><h2>Örnek cevaplar</h2>
<p class='not'>Her sorunun ilk cevabı. Tamamı olcumler.db dosyasındadır.
Marka adları vurgulanmıştır; <mark class="ben">{html.escape(ana)}</mark> ayrı renktedir.</p>{ornek}</section>
<section><h2>Yöntem ve sınırlılıklar</h2><ul class="not">
<li>Her soru {ayarlar.tekrar} kez sorulmuştur;
yapay zekâ cevapları her seferinde değişebildiği için sonuçlar oran olarak verilir.</li>
<li>Marka eşleştirme Türkçe karakterleri sadeleştirerek yapılır (NIKE = Nike = nıke).
Ek almış biçimler ("Nike'ın") eşleşir; kesme işaretsiz ekler ("Nikeler") eşleşmez.</li>
<li>Ortalama sıra, markanın cevapta kaçıncı anılan marka olduğudur (1 = ilk).</li>
<li>Güven aralıkları %95 Wilson skor aralığıdır. Aralıklar, aynı sorunun tekrarlarının bağımsız olduğu
varsayımıyla hesaplanmıştır; tekrarlar birbirine benzediği için gerçek belirsizlik daha geniş olabilir.</li>
<li>Model bilgisi modunda cevaplar modelin eğitim verisine, aramalı modda güncel {arama_adi.lower()}
sonuçlarına dayanır.</li>
<li>Birden çok sağlayıcı ölçüldüyse hepsine aynı sistem talimatı ve aynı sorular verilmiştir.</li>
</ul></section>
</main><footer>GEO Pusula {__version__} ile üretildi · Ölçüm no {olcum["id"]}</footer></body></html>"""
    yol.write_text(sayfa, encoding="utf-8")


def csv_yaz(
    a: Analiz,
    klasor: Path,
    parcalar: list[SaglayiciParcasi] | None = None,
    kaynak: KaynakAnalizi | None = None,
) -> None:
    with open(klasor / "marka_ozeti.csv", "w", newline="", encoding="utf-8-sig") as f:
        w = csv.writer(f, delimiter=";")
        w.writerow(
            [
                "marka",
                "gorunurluk",
                "ortalama_sira",
                "ilk_sirada",
                "ses_payi",
                "gecis_sayisi",
                "kaynak_gosterilme",
                "gorunurluk_alt",
                "gorunurluk_ust",
            ]
        )
        for x in a.markalar:
            w.writerow(
                [
                    x.ad,
                    f"{x.gorunurluk:.4f}",
                    f"{x.ortalama_sira:.2f}" if x.ortalama_sira else "",
                    f"{x.ilk_sirada:.4f}",
                    f"{x.ses_payi:.4f}",
                    x.gecis_sayisi,
                    x.kaynak_gosterilme,
                    f"{x.gorunurluk_alt:.4f}",
                    f"{x.gorunurluk_ust:.4f}",
                ]
            )
    with open(klasor / "soru_matrisi.csv", "w", newline="", encoding="utf-8-sig") as f:
        w = csv.writer(f, delimiter=";")
        markalar = [x.ad for x in a.markalar]
        w.writerow(["soru", *markalar])
        for s, d in a.soru_matrisi.items():
            w.writerow([s, *[f"{d[mk]:.4f}" for mk in markalar]])
    if parcalar and len(parcalar) > 1:
        with open(klasor / "saglayici_ozeti.csv", "w", newline="", encoding="utf-8-sig") as f:
            w = csv.writer(f, delimiter=";")
            w.writerow(["saglayici", "model", "marka", "gorunurluk", "gorunurluk_alt", "gorunurluk_ust", "maliyet_usd"])
            for p in parcalar:
                for x in p.analiz.markalar:
                    w.writerow(
                        [p.ad, p.model, x.ad, f"{x.gorunurluk:.4f}", f"{x.gorunurluk_alt:.4f}"]
                        + [f"{x.gorunurluk_ust:.4f}", f"{p.maliyet.toplam_usd:.6f}"]
                    )
    if kaynak and kaynak.alanlar:
        with open(klasor / "kaynak_alanlari.csv", "w", newline="", encoding="utf-8-sig") as f:
            w = csv.writer(f, delimiter=";")
            w.writerow(["alan_adi", "tur", "marka", "cevap_sayisi", "oran", "soru_sayisi"])
            for x in kaynak.alanlar:
                w.writerow([x.alan_adi, x.tur, x.marka or "", x.cevap_sayisi, f"{x.oran:.4f}", x.soru_sayisi])
