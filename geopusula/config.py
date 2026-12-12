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
    """USD cinsinden birim fiyatlar. Varsayılanlar Gemini'nindir; diğerleri VARSAYILAN_SAGLAYICILAR'da."""

    girdi_1m_token: float = 0.25
    cikti_1m_token: float = 1.50
    arama_1000_sorgu: float = 14.0
    aylik_ucretsiz_arama: int = 5000


# Sağlayıcı başına varsayılan model ve fiyat (USD). Kaynaklar, 2026-12-12 erişim:
#   gemini     https://ai.google.dev/gemini-api/docs/pricing
#   openai     https://developers.openai.com/api/docs/pricing (web search: 10 $/1000 çağrı)
#   perplexity https://docs.perplexity.ai/docs/agent-api/models.md (web_search: 2,5 $/1000, pricing.md)
#   anthropic  https://platform.claude.com/docs/en/about-claude/pricing (web search: 10 $/1000)
# Fiyatlar değişebilir; yapılandırmada her sağlayıcı için 'fiyat:' ile geçersiz kılınabilir.
VARSAYILAN_SAGLAYICILAR: dict[str, tuple[str, Fiyat]] = {
    "gemini": ("gemini-3.1-flash-lite", Fiyat()),
    "openai": ("gpt-6-luna", Fiyat(0.10, 0.50, 10.0, 0)),
    "perplexity": ("perplexity/sonar", Fiyat(0.25, 2.50, 2.5, 0)),
    "anthropic": ("claude-opus-5-5", Fiyat(4.0, 20.0, 10.0, 0)),
}


@dataclass
class SaglayiciAyari:
    ad: str
    model: str
    fiyat: Fiyat = field(default_factory=Fiyat)


def varsayilan_saglayici(ad: str, model: str | None = None) -> SaglayiciAyari:
    vmodel, vfiyat = VARSAYILAN_SAGLAYICILAR[ad]
    return SaglayiciAyari(ad, model or vmodel, Fiyat(**vfiyat.__dict__))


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
    # Boş bırakılırsa (eski tek sağlayıcılı yapılandırma) model ve fiyat ile tek bir Gemini sağlayıcısı kurulur.
    saglayicilar: list[SaglayiciAyari] = field(default_factory=list)
    uyarilar: list[str] = field(default_factory=list, repr=False, compare=False)

    def __post_init__(self) -> None:
        if not self.saglayicilar:
            self.saglayicilar = [SaglayiciAyari("gemini", self.model, self.fiyat)]

    @property
    def tum_markalar(self) -> list[Marka]:
        return [self.marka, *self.rakipler]

    def fiyat_bul(self, saglayici: str | None) -> Fiyat:
        """Bir sağlayıcının fiyatı: yapılandırmadan, yoksa varsayılanlardan."""
        for s in self.saglayicilar:
            if s.ad == saglayici:
                return s.fiyat
        if saglayici in VARSAYILAN_SAGLAYICILAR:
            return VARSAYILAN_SAGLAYICILAR[saglayici][1]
        return self.fiyat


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


def _fiyat(fiyat_veri: object, alan: str, temel: Fiyat, dosya: Path) -> Fiyat:
    """'fiyat:' sözlüğünü okur; verilmeyen alanlar `temel`den gelir."""
    gecerli = set(Fiyat.__dataclass_fields__)
    if not isinstance(fiyat_veri, dict) or set(fiyat_veri) - gecerli:
        bilinmeyen = ", ".join(sorted(set(fiyat_veri) - gecerli)) if isinstance(fiyat_veri, dict) else str(fiyat_veri)
        raise YapilandirmaHatasi(
            alan, f"bilinmeyen alan: {bilinmeyen}. Geçerli alanlar: {', '.join(sorted(gecerli))}.", dosya
        )
    degerler = dict(temel.__dict__)
    for k in fiyat_veri:
        degerler[k] = _sayi(fiyat_veri, k, int if k == "aylik_ucretsiz_arama" else float, None, dosya)
    return Fiyat(**degerler)


def _saglayicilar(liste: object, dosya: Path) -> list[SaglayiciAyari]:
    """'saglayicilar:' listesi. Öğe ya ad (ör. '- openai') ya da 'ad/model/fiyat' sözlüğü olabilir."""
    if not isinstance(liste, list) or not liste:
        raise YapilandirmaHatasi("saglayicilar", "en az bir sağlayıcı içeren bir liste bekleniyordu.", dosya)
    sonuc: list[SaglayiciAyari] = []
    for i, oge in enumerate(liste):
        alan = f"saglayicilar[{i}]"
        d = {"ad": oge} if isinstance(oge, str) else oge
        if not isinstance(d, dict) or not str(d.get("ad") or "").strip():
            raise YapilandirmaHatasi(alan, "sağlayıcı adı ya da 'ad:' içeren bir sözlük bekleniyordu.", dosya)
        ad = str(d["ad"]).strip().lower()
        if ad not in VARSAYILAN_SAGLAYICILAR:
            raise YapilandirmaHatasi(
                f"{alan}.ad", f"bilinmeyen sağlayıcı '{ad}'. Geçerli: {', '.join(VARSAYILAN_SAGLAYICILAR)}.", dosya
            )
        if any(s.ad == ad for s in sonuc):
            raise YapilandirmaHatasi(alan, f"'{ad}' listede iki kez geçiyor.", dosya)
        bilinmeyen = set(d) - {"ad", "model", "fiyat"}
        if bilinmeyen:
            raise YapilandirmaHatasi(
                alan, f"bilinmeyen alan: {', '.join(sorted(bilinmeyen))}. Geçerli: ad, model, fiyat.", dosya
            )
        varsayilan = varsayilan_saglayici(ad, str(d["model"]) if d.get("model") else None)
        if "fiyat" in d:
            varsayilan.fiyat = _fiyat(d["fiyat"] or {}, f"{alan}.fiyat", varsayilan.fiyat, dosya)
        sonuc.append(varsayilan)
    return sonuc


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

    if "saglayicilar" in veri:
        for eski in ("model", "fiyat"):
            if eski in veri:
                raise YapilandirmaHatasi(
                    eski,
                    f"'saglayicilar' listesi varken üst düzey '{eski}' kullanılamaz; "
                    f"onu ilgili sağlayıcının altına taşıyın (ör. '- ad: gemini' altında '{eski}: ...').",
                    yol,
                )
        saglayicilar = _saglayicilar(veri["saglayicilar"], yol)
    else:  # eski tek sağlayıcılı biçim: üst düzey model ve fiyat Gemini'ye aittir
        gemini = varsayilan_saglayici("gemini", str(veri["model"]) if veri.get("model") else None)
        gemini.fiyat = _fiyat(veri.get("fiyat") or {}, "fiyat", Fiyat(), yol)
        saglayicilar = [gemini]

    marka = _marka(veri["marka"], "marka", yol)
    rakipler = [_marka(r, f"rakipler[{i}]", yol) for i, r in enumerate(rakip_veri)]
    _ayni_adlari_denetle([marka, *rakipler], yol)

    ayarlar = Ayarlar(
        proje=str(veri["proje"]),
        marka=marka,
        rakipler=rakipler,
        sorular=sorular,
        model=saglayicilar[0].model,
        tekrar=tekrar,
        arama=bool(veri.get("arama", False)),
        bekleme_saniye=bekleme,
        fiyat=saglayicilar[0].fiyat,
        max_maliyet_usd=max_maliyet,
        saglayicilar=saglayicilar,
        **tahminler,
    )
    ayarlar.uyarilar = soru_uyarilari(sorular, ayarlar.tum_markalar)
    return ayarlar
