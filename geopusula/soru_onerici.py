"""Kategori için marka adı içermeyen tüketici sorusu önerileri (API çağırmaz, ücretsizdir).

Sorular hazır kalıplardan üretilir; kategori adı ek almadan kullanılır (ör. "koşu ayakkabısı alırken ..."),
böylece Türkçe ünlü uyumu bozulmaz. Öneriler başlangıç noktasıdır: listeyi okuyup kendi kitlenize göre düzenleyin.
"""

from __future__ import annotations

import yaml

from .config import Marka, soru_uyarilari

# Tüketicinin farklı niyetlerini kapsayan kalıplar: genel öneri, fiyat, kalite, başlangıç, yerli, karşılaştırma...
KALIPLAR = [
    "{k} için en iyi markalar hangileri?",
    "{k} alırken hangi markalara bakmalıyım?",
    "Uygun fiyatlı ve kaliteli {k} için hangi markayı önerirsin?",
    "Yeni başlayan biri için {k} konusunda hangi markalar iyi?",
    "Fiyat performans açısından en iyi {k} markası hangisi?",
    "Türkiye'de {k} için en çok tercih edilen markalar hangileri?",
    "{k} için yerli marka önerir misin?",
    "Uzun ömürlü {k} arıyorum, hangi markaları önerirsin?",
    "{k} konusunda en güvenilir markalar hangileri?",
    "Bütçem kısıtlı, {k} için hangi markaya yönelmeliyim?",
    "Premium {k} için hangi markalar öne çıkıyor?",
    "{k} için kullanıcı yorumları en iyi olan markalar hangileri?",
    "Hediye olarak {k} almak istiyorum, hangi markayı seçmeliyim?",
    "{k} almadan önce hangi markaları karşılaştırmalıyım?",
    "{k} için garanti ve satış sonrası hizmeti iyi olan markalar hangileri?",
    "Online alışverişte {k} için hangi markalar güvenilir?",
    "Çevre dostu {k} üreten markalar hangileri?",
    "{k} için en yenilikçi markalar hangileri?",
    "Profesyoneller {k} konusunda hangi markaları kullanıyor?",
    "{k} için kalitesiyle bilinen markaları sıralar mısın?",
    "Öğrenci bütçesine uygun {k} için hangi markaları önerirsin?",
    "{k} seçerken hangi markalar hayal kırıklığı yaratmaz?",
    "Ailem için {k} almak istiyorum, hangi markalar uygun?",
    "{k} için Türkiye'de kolay bulunan markalar hangileri?",
    "Son yıllarda {k} konusunda öne çıkan markalar hangileri?",
]


def soru_oner(kategori: str, sayi: int = 20) -> list[str]:
    """Kategori için en çok `sayi` soru (kalıp sayısından fazlası istenirse hepsi)."""
    kategori = " ".join(kategori.split())
    if not kategori:
        raise ValueError("Kategori boş olamaz (ör. --kategori 'koşu ayakkabısı').")
    if sayi < 1:
        raise ValueError("--sayi en az 1 olmalı.")
    sorular = []
    for kalip in KALIPLAR[:sayi]:
        soru = kalip.format(k=kategori)
        sorular.append(soru[0].upper() + soru[1:])
    return sorular


def yaml_metni(kategori: str, sorular: list[str], uyarilar: list[str]) -> str:
    bas = [
        f"# GEO Pusula soru önerileri · kategori: {kategori}",
        "# Kalıplardan üretildi; okuyup kendi kitlenize göre düzenleyin, sonra yapılandırmanıza yapıştırın.",
    ]
    bas += [f"# UYARI: {u}" for u in uyarilar]
    govde = yaml.safe_dump({"sorular": sorular}, allow_unicode=True, sort_keys=False, width=1000)
    return "\n".join(bas) + "\n" + govde


def marka_uyarilari(sorular: list[str], markalar: list[Marka]) -> list[str]:
    """Kategori adı bir marka adı içeriyorsa (ör. 'Nike ayakkabı') aynı uyarıyı verir."""
    return soru_uyarilari(sorular, markalar)
