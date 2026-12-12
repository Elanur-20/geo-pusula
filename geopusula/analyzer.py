"""Cevaplarda marka geçişlerini bulur ve görünürlük metriklerini hesaplar."""

from __future__ import annotations

import re
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from functools import lru_cache

from .config import Ayarlar, Marka
from .istatistik import wilson
from .providers.base import Cevap

_TR = str.maketrans(
    {
        "İ": "i",
        "I": "i",
        "ı": "i",
        "Ş": "s",
        "ş": "s",
        "Ğ": "g",
        "ğ": "g",
        "Ü": "u",
        "ü": "u",
        "Ö": "o",
        "ö": "o",
        "Ç": "c",
        "ç": "c",
        "’": "'",
    }
)


def normallestir(metin: str) -> str:
    """Türkçe karakterleri sadeleştirip küçük harfe çevirir (NIKE, Nike, nıke -> nike)."""
    return metin.translate(_TR).lower()


def _haritali_normallestir(metin: str) -> tuple[str, list[int]]:
    """Normalleştirilmiş metin ve her karakterinin orijinal metindeki konumu.

    Bazı karakterler küçültülünce iki karaktere dönüşebildiği için konumlar ayrıca tutulur.
    """
    parcalar, harita = [], []
    for i, ch in enumerate(metin):
        n = normallestir(ch)
        parcalar.append(n)
        harita.extend([i] * len(n))
    return "".join(parcalar), harita


@lru_cache(maxsize=1024)
def _desen(ad: str) -> re.Pattern:
    # Sol ve sağ sınır: harf/rakam olmayan karakter. "Nike'ın" eşleşir, "Nikeler" eşleşmez.
    return re.compile(r"(?<![a-z0-9])" + re.escape(normallestir(ad)) + r"(?![a-z0-9])")


def gecis_konumlari(metin: str, marka: Marka) -> list[tuple[int, int]]:
    """Markanın (ve takma adlarının) orijinal metindeki geçişleri: [(başlangıç, bitiş), ...].

    - `haric_tut` ifadelerinin içinde kalan geçişler sayılmaz ("puma hayvanı").
    - `buyuk_harf_duyarli` ise yalnız orijinal metinde büyük harfle başlayan geçişler sayılır.
    """
    if not metin:
        return []
    norm, harita = _haritali_normallestir(metin)
    haric = [m.span() for ifade in marka.haric_tut for m in _desen(ifade).finditer(norm)]
    konumlar = set()
    for ad in marka.tum_adlar:
        for m in _desen(ad).finditer(norm):
            bas, son = m.span()
            if any(hb <= bas and son <= hs for hb, hs in haric):
                continue
            o_bas, o_son = harita[bas], harita[son - 1] + 1
            if marka.buyuk_harf_duyarli and not metin[o_bas].isupper():
                continue
            konumlar.add((o_bas, o_son))
    return sorted(konumlar)


def ilk_gecis(metin: str, marka: Marka) -> int | None:
    """Markanın (veya takma adlarının) metindeki ilk geçiş konumu; yoksa None."""
    konumlar = gecis_konumlari(metin, marka)
    return konumlar[0][0] if konumlar else None


def siralama(metin: str, markalar: list[Marka]) -> dict[str, int]:
    """Cevapta geçen markaları ilk geçiş sırasına göre numaralandırır (1 = ilk anılan)."""
    gecenler = [(k, m.ad) for m in markalar if (k := ilk_gecis(metin, m)) is not None]
    return {ad: i for i, (_, ad) in enumerate(sorted(gecenler), 1)}


@dataclass
class MarkaSonucu:
    ad: str
    gorunurluk: float  # markanın geçtiği cevap oranı
    ortalama_sira: float | None
    ilk_sirada: float  # ilk anılan marka olduğu cevap oranı
    ses_payi: float  # tüm marka geçişleri içindeki pay
    gecis_sayisi: int
    kaynak_gosterilme: int = 0  # kendi alan adının kaynak olarak gösterildiği cevap sayısı
    gorunurluk_alt: float = 0.0  # %95 Wilson güven aralığı
    gorunurluk_ust: float = 0.0
    ilk_sirada_alt: float = 0.0
    ilk_sirada_ust: float = 0.0


@dataclass
class Analiz:
    toplam_cevap: int
    markalar: list[MarkaSonucu]
    soru_matrisi: dict[str, dict[str, float]]  # soru -> marka -> görünürlük
    kaynak_alanlari: list[tuple[str, int]]
    girdi_token: int
    cikti_token: int
    arama_sorgusu: int
    ort_sure_ms: float
    hic_marka_yok: int = 0
    ornek_cevaplar: list[dict] = field(default_factory=list)


def analiz_et(ayarlar: Ayarlar, kayitlar: list[dict]) -> Analiz:
    markalar = ayarlar.tum_markalar
    n = len(kayitlar)
    gecis = Counter()
    ilk = Counter()
    sira_top = defaultdict(list)
    kaynak_say = Counter()
    soru_say = Counter()
    soru_gecis = defaultdict(Counter)
    alanlar = Counter()
    gt = ct = sorgu = sure = bos = 0

    for k in kayitlar:
        c: Cevap = k["cevap"]
        s = siralama(c.metin, markalar)
        soru_say[k["soru"]] += 1
        if not s:
            bos += 1
        for ad, r in s.items():
            gecis[ad] += 1
            sira_top[ad].append(r)
            soru_gecis[k["soru"]][ad] += 1
            if r == 1:
                ilk[ad] += 1
        cevap_alanlari = {kay.alan_adi for kay in c.kaynaklar if kay.alan_adi}
        alanlar.update(cevap_alanlari)
        for m in markalar:
            if m.alan_adi and any(a == m.alan_adi or a.endswith("." + m.alan_adi) for a in cevap_alanlari):
                kaynak_say[m.ad] += 1
        gt += c.girdi_token
        ct += c.cikti_token
        sorgu += len(c.arama_sorgulari)
        sure += c.sure_ms

    toplam_gecis = sum(gecis.values()) or 1
    sonuclar = [
        MarkaSonucu(
            ad=m.ad,
            gorunurluk=gecis[m.ad] / n if n else 0.0,
            ortalama_sira=(sum(sira_top[m.ad]) / len(sira_top[m.ad])) if sira_top[m.ad] else None,
            ilk_sirada=ilk[m.ad] / n if n else 0.0,
            ses_payi=gecis[m.ad] / toplam_gecis,
            gecis_sayisi=gecis[m.ad],
            kaynak_gosterilme=kaynak_say[m.ad],
            gorunurluk_alt=wilson(gecis[m.ad], n)[0],
            gorunurluk_ust=wilson(gecis[m.ad], n)[1],
            ilk_sirada_alt=wilson(ilk[m.ad], n)[0],
            ilk_sirada_ust=wilson(ilk[m.ad], n)[1],
        )
        for m in markalar
    ]
    matris = {
        soru: {m.ad: soru_gecis[soru][m.ad] / soru_say[soru] for m in markalar}
        for soru in ayarlar.sorular
        if soru_say[soru]
    }
    ornekler = (
        [{"soru": k["soru"], "metin": k["cevap"].metin} for k in kayitlar if k["tekrar_no"] == 1]
        if kayitlar and "tekrar_no" in kayitlar[0]
        else []
    )
    return Analiz(
        toplam_cevap=n,
        markalar=sonuclar,
        soru_matrisi=matris,
        kaynak_alanlari=alanlar.most_common(15),
        girdi_token=gt,
        cikti_token=ct,
        arama_sorgusu=sorgu,
        ort_sure_ms=(sure / n if n else 0),
        hic_marka_yok=bos,
        ornek_cevaplar=ornekler,
    )
