"""Kaynak analizi: aramalı modda asistanların hangi sitelere dayandığı ve markanın sitesinin bunlar arasında olup
olmadığı. Yalnız aramalı ölçümlerde anlamlıdır (model bilgisi modunda kaynak dönmez)."""

from __future__ import annotations

from collections import Counter, defaultdict
from dataclasses import dataclass, field

from .analyzer import ilk_gecis
from .config import Ayarlar, Marka

MARKA_SITESI, RAKIP_SITESI, DIGER = "marka_sitesi", "rakip_sitesi", "diger"
TUR_ADI = {MARKA_SITESI: "Ölçülen markanın sitesi", RAKIP_SITESI: "Rakip sitesi", DIGER: "Diğer siteler"}


@dataclass
class AlanSatiri:
    alan_adi: str
    cevap_sayisi: int  # bu alan adının kaynak gösterildiği cevap sayısı
    oran: float  # tüm cevaplar içindeki oran
    soru_sayisi: int  # kaç farklı soruda kaynak gösterildi
    tur: str  # marka_sitesi | rakip_sitesi | diger
    marka: str | None = None  # tür marka/rakip sitesiyse hangi marka


@dataclass
class MarkaKaynagi:
    marka: str
    alan_adi: str | None  # yapılandırmada tanımlı değilse None
    cevap_sayisi: int  # sitesinin kaynak gösterildiği cevap sayısı
    oran: float  # tüm cevaplar içinde
    anildigi_cevap: int  # markanın metinde geçtiği cevap sayısı
    anilip_kaynak: int  # hem anılıp hem sitesi kaynak gösterilen cevap sayısı


@dataclass
class KaynakAnalizi:
    toplam_cevap: int
    kaynakli_cevap: int  # en az bir kaynak dönen cevap
    alanlar: list[AlanSatiri]  # tam liste, en çoktan aza
    tur_dagilimi: dict[str, int]  # tür -> kaynak gösterilme sayısı (cevap × alan adı)
    marka_kaynaklari: list[MarkaKaynagi]
    icgoruler: list[str] = field(default_factory=list)


def _sahip(alan: str, markalar: list[Marka]) -> Marka | None:
    for m in markalar:
        if m.alan_adi:
            hedef = m.alan_adi.lower().removeprefix("www.")
            if alan == hedef or alan.endswith("." + hedef):
                return m
    return None


def _yuzde(x: float) -> str:
    return f"%{x * 100:.0f}"


def kaynak_analizi(ayarlar: Ayarlar, kayitlar: list[dict]) -> KaynakAnalizi:
    n = len(kayitlar)
    ana = ayarlar.marka
    markalar = ayarlar.tum_markalar
    alan_cevap: Counter[str] = Counter()
    alan_sorular: dict[str, set[str]] = defaultdict(set)
    marka_kaynak: Counter[str] = Counter()
    anilan: Counter[str] = Counter()
    anilip_kaynak: Counter[str] = Counter()
    kaynakli = 0

    for k in kayitlar:
        c = k["cevap"]
        alanlar = {kay.alan_adi.lower().removeprefix("www.") for kay in c.kaynaklar if kay.alan_adi}
        if alanlar:
            kaynakli += 1
        for alan in alanlar:
            alan_cevap[alan] += 1
            alan_sorular[alan].add(k["soru"])
        kaynak_markalari = {m.ad for alan in alanlar if (m := _sahip(alan, markalar))}
        for m in markalar:
            anildi = ilk_gecis(c.metin, m) is not None
            anilan[m.ad] += anildi
            if m.ad in kaynak_markalari:
                marka_kaynak[m.ad] += 1
                anilip_kaynak[m.ad] += anildi

    satirlar = []
    tur_dagilimi = {MARKA_SITESI: 0, RAKIP_SITESI: 0, DIGER: 0}
    for alan, sayi in sorted(alan_cevap.items(), key=lambda kv: (-kv[1], kv[0])):
        m = _sahip(alan, markalar)
        tur = DIGER if m is None else (MARKA_SITESI if m is ana else RAKIP_SITESI)
        tur_dagilimi[tur] += sayi
        satirlar.append(
            AlanSatiri(alan, sayi, sayi / n if n else 0.0, len(alan_sorular[alan]), tur, m.ad if m else None)
        )

    marka_satirlari = [
        MarkaKaynagi(
            marka=m.ad,
            alan_adi=m.alan_adi,
            cevap_sayisi=marka_kaynak[m.ad],
            oran=marka_kaynak[m.ad] / n if n else 0.0,
            anildigi_cevap=anilan[m.ad],
            anilip_kaynak=anilip_kaynak[m.ad],
        )
        for m in markalar
    ]
    sonuc = KaynakAnalizi(n, kaynakli, satirlar, tur_dagilimi, marka_satirlari)
    sonuc.icgoruler = _icgoruler(ayarlar, sonuc)
    return sonuc


def _icgoruler(ayarlar: Ayarlar, a: KaynakAnalizi) -> list[str]:
    """Yalnız ölçülen veriden çıkan, sayıyla desteklenmiş kısa tespitler."""
    if not a.toplam_cevap:
        return []
    if not a.kaynakli_cevap:
        return ["Aramalı modda olmasına rağmen hiçbir cevapta kaynak dönmedi; kaynak analizi yapılamadı."]
    ana = ayarlar.marka
    benim = next(m for m in a.marka_kaynaklari if m.marka == ana.ad)
    rakipler = sorted(
        (m for m in a.marka_kaynaklari if m.marka != ana.ad and m.cevap_sayisi), key=lambda m: -m.cevap_sayisi
    )
    sonuc = [
        f"Kaynak gösterilen cevap: {a.kaynakli_cevap}/{a.toplam_cevap} ({_yuzde(a.kaynakli_cevap / a.toplam_cevap)}). "
        f"Toplam {len(a.alanlar)} farklı site kaynak gösterildi."
    ]
    if not ana.alan_adi:
        sonuc.append(
            f"{ana.ad} için 'alan_adi' tanımlı değil; sitesinin kaynak gösterilip gösterilmediği ölçülemedi. "
            "Yapılandırmada marka altına 'alan_adi: ...' ekleyin."
        )
    elif benim.cevap_sayisi:
        metin = (
            f"{ana.ad} sitesi ({ana.alan_adi}) {benim.cevap_sayisi} cevapta kaynak gösterildi ({_yuzde(benim.oran)})."
        )
        if benim.anildigi_cevap:
            metin += (
                f" Markanın adının geçtiği {benim.anildigi_cevap} cevaptan {benim.anilip_kaynak} tanesinde "
                "kendi sitesi de kaynaktı."
            )
        sonuc.append(metin)
    else:
        metin = f"{ana.ad} sitesi ({ana.alan_adi}) hiçbir cevapta kaynak gösterilmedi."
        if rakipler:
            r = rakipler[0]
            metin += f" Buna karşılık rakip {r.marka} sitesi ({r.alan_adi}) {r.cevap_sayisi} cevapta kaynak gösterildi."
        sonuc.append(metin)
    ilk = a.alanlar[0]
    tur = {
        MARKA_SITESI: "ölçülen markanın sitesi",
        RAKIP_SITESI: f"rakip {ilk.marka} sitesi",
        DIGER: "marka sitesi değil",
    }
    sonuc.append(
        f"En çok kaynak gösterilen site: {ilk.alan_adi} ({tur[ilk.tur]}), {ilk.cevap_sayisi} cevapta "
        f"({_yuzde(ilk.oran)}) ve {ilk.soru_sayisi} farklı soruda."
    )
    toplam = sum(a.tur_dagilimi.values())
    diger = a.tur_dagilimi[DIGER] / toplam
    metin = (
        f"Kaynak gösterilmelerin {_yuzde(diger)} kadarı marka siteleri dışından (forum, haber, karşılaştırma, "
        "pazaryeri vb.) geliyor"
    )
    sonuc.append(
        metin + "; bu sitelerde yer almak, markanın kendi sitesinden daha belirleyici olabilir."
        if diger >= 0.5
        else metin + "."
    )
    return sonuc
