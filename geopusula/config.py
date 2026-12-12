"""Ölçüm yapılandırmasını (YAML) okur ve doğrular."""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass, field
from pathlib import Path

import yaml


@dataclass
class Marka:
    ad: str
    takma_adlar: list[str] = field(default_factory=list)
    alan_adi: str | None = None
    haric_tut: list[str] = field(default_factory=list)  # bu ifadelerin içindeki geçişler sayılmaz
    buyuk_harf_duyarli: bool = False  # yalnız büyük harfle başlayan geçişler sayılır

    @property
    def tum_adlar(self) -> list[str]:
        return [self.ad, *self.takma_adlar]


@dataclass
class Fiyat:
    """USD cinsinden birim fiyatlar (Gemini API fiyat sayfasından)."""

    girdi_1m_token: float = 0.25
    cikti_1m_token: float = 1.50
    arama_1000_sorgu: float = 14.0
    aylik_ucretsiz_arama: int = 5000


@dataclass
class Ayarlar:
    proje: str
    marka: Marka
    rakipler: list[Marka]
    sorular: list[str]
    model: str = "gemini-3.1-flash-lite"
    tekrar: int = 3
    arama: bool = False
    bekleme_saniye: float = 4.0
    fiyat: Fiyat = field(default_factory=Fiyat)
    # --dry-run tahmini için (önceki ölçüm yoksa). İlk gerçek ölçüm: 1.647/30 ≈ 55 girdi, 8.733/30 ≈ 291 çıktı.
    tahmini_girdi_token: float = 55
    tahmini_cikti_token: float = 300
    tahmini_arama: float = 1.0  # aramalı modda sorgu başına
    max_maliyet_usd: float | None = None
    uyarilar: list[str] = field(default_factory=list, repr=False, compare=False)

    @property
    def tum_markalar(self) -> list[Marka]:
        return [self.marka, *self.rakipler]


_TAHMIN_VARSAYILAN = {"tahmini_girdi_token": 55.0, "tahmini_cikti_token": 300.0, "tahmini_arama": 1.0}


class YapilandirmaHatasi(ValueError):
    """Kullanıcı dostu yapılandırma hatası: hangi alan, ne bekleniyordu."""

    def __init__(self, alan: str, mesaj: str, dosya: Path | None = None):
        self.alan = alan
        yer = f"{dosya}: " if dosya else ""
        super().__init__(f"{yer}'{alan}' alanı: {mesaj}")


def _marka(d: object, alan: str, dosya: Path) -> Marka:
    if isinstance(d, str):
        if not d.strip():
            raise YapilandirmaHatasi(alan, "marka adı boş olamaz.", dosya)
        return Marka(ad=d.strip())
    if not isinstance(d, dict):
        raise YapilandirmaHatasi(
            alan, f"marka adı (metin) ya da 'ad:' içeren bir sözlük bekleniyordu, '{d}' geldi.", dosya
        )
    if not str(d.get("ad") or "").strip():
        raise YapilandirmaHatasi(f"{alan}.ad", "marka adı zorunlu (ör. 'ad: Lescon').", dosya)
    takma = d.get("takma_adlar") or []
    if not isinstance(takma, list):
        raise YapilandirmaHatasi(f"{alan}.takma_adlar", "liste bekleniyordu (ör. ['Lescon Spor']).", dosya)
    haric = d.get("haric_tut") or []
    if not isinstance(haric, list):
        raise YapilandirmaHatasi(f"{alan}.haric_tut", "liste bekleniyordu (ör. ['puma hayvanı']).", dosya)
    buyuk = d.get("buyuk_harf_duyarli", False)
    if not isinstance(buyuk, bool):
        raise YapilandirmaHatasi(
            f"{alan}.buyuk_harf_duyarli", f"true ya da false bekleniyordu, '{buyuk}' geldi.", dosya
        )
    return Marka(
        ad=str(d["ad"]).strip(),
        takma_adlar=[str(t) for t in takma],
        alan_adi=d.get("alan_adi"),
        haric_tut=[str(h) for h in haric if str(h).strip()],
        buyuk_harf_duyarli=buyuk,
    )


def _sayi(veri: dict, alan: str, tur: type, varsayilan, dosya: Path):
    deger = veri.get(alan, varsayilan)
    try:
        return tur(deger)
    except (TypeError, ValueError):
        beklenen = "tam sayı" if tur is int else "sayı"
        raise YapilandirmaHatasi(alan, f"{beklenen} bekleniyordu, '{deger}' geldi.", dosya) from None


def _ayni_adlari_denetle(markalar: list[Marka], dosya: Path) -> None:
    """Aynı ad (veya takma ad) iki farklı markada tanımlanmışsa hata verir."""
    from .analyzer import normallestir  # analyzer config'i içe aktardığı için burada

    sahibi: dict[str, str] = {}
    for m in markalar:
        for ad in {normallestir(a) for a in m.tum_adlar}:
            if ad in sahibi:
                raise YapilandirmaHatasi(
                    "marka/rakipler",
                    f"'{ad}' adı hem '{sahibi[ad]}' hem '{m.ad}' için tanımlanmış; her marka adı bir kez geçmeli.",
                    dosya,
                )
            sahibi[ad] = m.ad


def soru_uyarilari(sorular: list[str], markalar: list[Marka]) -> list[str]:
    """Marka ya da rakip adı içeren sorular için uyarı metinleri üretir."""
    from .analyzer import ilk_gecis

    uyarilar = []
    for soru in sorular:
        gecenler = [m.ad for m in markalar if ilk_gecis(soru, m) is not None]
        if gecenler:
            uyarilar.append(
                f"Bu soru marka adı içeriyor ({', '.join(gecenler)}), görünürlük yapay olarak yükselir: {soru}"
            )
    return uyarilar


def config_ozeti(ayarlar: Ayarlar) -> str:
    """Soru listesi ve markaların SHA-256 özeti.

    Aynı özete sahip ölçümler karşılaştırılabilir: yarım ölçüme devam ve trend bunu kullanır.
    Model, mod ve tekrar sayısı özete girmez; onlar ölçüm kaydında ayrıca tutulur.
    """
    veri = {
        "sorular": ayarlar.sorular,
        "markalar": [[m.ad, *sorted(m.takma_adlar)] for m in ayarlar.tum_markalar],
    }
    return hashlib.sha256(json.dumps(veri, ensure_ascii=False, sort_keys=True).encode("utf-8")).hexdigest()


def yukle(yol: str | Path) -> Ayarlar:
    yol = Path(yol)
    if not yol.exists():
        raise FileNotFoundError(f"Yapılandırma dosyası bulunamadı: {yol}")
    try:
        veri = yaml.safe_load(yol.read_text(encoding="utf-8")) or {}
    except yaml.YAMLError as e:
        raise YapilandirmaHatasi(
            "(dosya)", f"YAML okunamadı, girinti ve iki nokta üst üsteleri kontrol edin. {e}", yol
        ) from e
    if not isinstance(veri, dict):
        raise YapilandirmaHatasi("(dosya)", "'alan: değer' satırlarından oluşan bir YAML bekleniyordu.", yol)

    for alan, ornek in (("proje", "proje: Markam"), ("marka", "marka: {ad: Markam}"), ("sorular", "sorular: [...]")):
        if alan not in veri or veri[alan] in (None, ""):
            raise YapilandirmaHatasi(alan, f"zorunlu alan eksik (ör. '{ornek}').", yol)

    if not isinstance(veri["sorular"], list):
        raise YapilandirmaHatasi("sorular", "soru listesi bekleniyordu ('- ' ile başlayan satırlar).", yol)
    sorular = [str(s).strip() for s in veri["sorular"] if s is not None and str(s).strip()]
    if not sorular:
        raise YapilandirmaHatasi("sorular", "en az bir soru gerekli.", yol)

    rakip_veri = veri.get("rakipler") or []
    if not isinstance(rakip_veri, list) or not rakip_veri:
        raise YapilandirmaHatasi("rakipler", "en az bir rakip içeren bir liste gerekli (ör. '- ad: Nike').", yol)

    tekrar = _sayi(veri, "tekrar", int, 3, yol)
    if tekrar < 1:
        raise YapilandirmaHatasi("tekrar", f"en az 1 olmalı, {tekrar} geldi.", yol)
    bekleme = _sayi(veri, "bekleme_saniye", float, 4.0, yol)
    tahminler = {k: _sayi(veri, k, float, v, yol) for k, v in _TAHMIN_VARSAYILAN.items()}
    for k, v in tahminler.items():
        if v < 0:
            raise YapilandirmaHatasi(k, f"negatif olamaz, {v} geldi.", yol)
    max_maliyet = None if veri.get("max_maliyet_usd") is None else _sayi(veri, "max_maliyet_usd", float, None, yol)
    if max_maliyet is not None and max_maliyet <= 0:
        raise YapilandirmaHatasi("max_maliyet_usd", f"0'dan büyük olmalı, {max_maliyet} geldi.", yol)

    fiyat_veri = veri.get("fiyat") or {}
    gecerli = set(Fiyat.__dataclass_fields__)
    if not isinstance(fiyat_veri, dict) or set(fiyat_veri) - gecerli:
        bilinmeyen = ", ".join(sorted(set(fiyat_veri) - gecerli)) if isinstance(fiyat_veri, dict) else str(fiyat_veri)
        raise YapilandirmaHatasi("fiyat", f"bilinmeyen alan: {bilinmeyen}. Geçerli alanlar: {', '.join(gecerli)}.", yol)
    fiyat = Fiyat(
        **{k: _sayi(fiyat_veri, k, int if k == "aylik_ucretsiz_arama" else float, None, yol) for k in fiyat_veri}
    )

    marka = _marka(veri["marka"], "marka", yol)
    rakipler = [_marka(r, f"rakipler[{i}]", yol) for i, r in enumerate(rakip_veri)]
    _ayni_adlari_denetle([marka, *rakipler], yol)

    ayarlar = Ayarlar(
        proje=str(veri["proje"]),
        marka=marka,
        rakipler=rakipler,
        sorular=sorular,
        model=str(veri.get("model", "gemini-3.1-flash-lite")),
        tekrar=tekrar,
        arama=bool(veri.get("arama", False)),
        bekleme_saniye=bekleme,
        fiyat=fiyat,
        max_maliyet_usd=max_maliyet,
        **tahminler,
    )
    ayarlar.uyarilar = soru_uyarilari(sorular, ayarlar.tum_markalar)
    return ayarlar
