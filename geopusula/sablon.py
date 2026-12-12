"""`geo-pusula init` için açıklamalı yapılandırma şablonu."""

from __future__ import annotations

from pathlib import Path

SABLON = """\
# GEO Pusula yapılandırması
# Bu dosyayı düzenleyin, önce tahmini maliyeti görün, sonra ölçün:
#   geo-pusula olc -c {dosya_adi} --dry-run
#   geo-pusula olc -c {dosya_adi}
# Belgeler: https://github.com/Elanur-20/geo-pusula

# Raporun başlığı ve çıktı klasörünün adı (cikti/<proje-adi>/)
proje: Markam Ölçümü

# Görünürlüğünü ölçtüğünüz marka
marka:
  ad: Markam                 # Cevaplarda aranacak ana ad (büyük/küçük harf ve Türkçe karakter fark etmez)
  takma_adlar: []            # Aynı markanın başka yazımları, ör. ["Markam Store", "Markam TR"]
  alan_adi: markam.com.tr    # Sitesi kaynak gösteriliyor mu? (yalnızca aramalı modda ölçülür)

# Karşılaştırılacak rakipler (en az bir tane). Her biri için ad zorunlu, diğerleri isteğe bağlı.
rakipler:
  - ad: Rakip Bir
    alan_adi: rakipbir.com
  - ad: Rakip İki
    takma_adlar: []
    # Marka adı sıradan bir kelimeyse (ör. Puma, Apple) yanlış eşleşmeyi önlemek için:
    # haric_tut: ["puma hayvanı", "pumalar"]   # bu ifadelerin içindeki geçişler sayılmaz
    # buyuk_harf_duyarli: true                 # yalnız büyük harfle başlayan geçişler sayılır

# Tüketicinin yapay zekâya soracağı KATEGORİ soruları (en az bir tane).
# Soruda marka ya da rakip adı geçmesin: görünürlük yapay olarak yükselir (araç uyarı verir).
sorular:
  - Bu kategoride en iyi markalar hangileri?
  - Uygun fiyatlı ve kaliteli bir ürün için hangi markaya bakmalıyım?
  - Yeni başlayan biri için hangi markayı önerirsin?

# Hangi yapay zekâ asistanlarına sorulsun? Her sağlayıcının anahtarı .env dosyasında olmalı:
#   gemini      GEMINI_API_KEY       (ücretsiz katmanı var; aramalı mod faturalandırma ister)
#   openai      OPENAI_API_KEY       pip install "geo-pusula[openai]"
#   perplexity  PERPLEXITY_API_KEY   pip install "geo-pusula[perplexity]"
#   anthropic   ANTHROPIC_API_KEY    pip install "geo-pusula[anthropic]"   (ya da: ant auth login)
# Model ve fiyat yazılmazsa varsayılanlar kullanılır; fiyatlar değişebilir, sağlayıcının fiyat sayfasından
# kontrol edip 'fiyat:' altına yazın. Tek sağlayıcıyla ölçmek için: geo-pusula olc -c ... --saglayici openai
saglayicilar:
  - ad: gemini
    model: gemini-3.1-flash-lite
    fiyat:
      girdi_1m_token: 0.25       # 1 milyon girdi token'ı (USD)
      cikti_1m_token: 1.50       # 1 milyon çıktı token'ı
      arama_1000_sorgu: 14.0     # 1.000 arama sorgusu (aramalı mod)
      aylik_ucretsiz_arama: 5000 # Aylık ücretsiz arama kotası
  # - ad: openai                 # varsayılan model: gpt-6-luna
  # - ad: perplexity             # varsayılan model: perplexity/sonar
  # - ad: anthropic              # varsayılan model: claude-opus-5-5

tekrar: 3                      # Her soru, her sağlayıcıya kaç kez sorulsun (en az 1). 3+ önerilir.
arama: false                   # true: web aramalı cevap (daha gerçekçi, aramalar ücretlidir)
bekleme_saniye: 4              # İstekler arası bekleme; ücretsiz katmanın hız sınırı için

# Bütçe ve tahmin (isteğe bağlı)
# max_maliyet_usd: 0.50        # Bu tutara (USD) gelince ölçüm düzgünce durur; --max-maliyet bunu ezer
tahmini_girdi_token: 55        # --dry-run tahmini: sorgu başı girdi token'ı (önceki ölçüm varsa o kullanılır)
tahmini_cikti_token: 300       # --dry-run tahmini: sorgu başı çıktı token'ı
tahmini_arama: 1.0             # --dry-run tahmini: aramalı modda sorgu başı arama sayısı
"""


def sablon_yaz(yol: str | Path, zorla: bool = False) -> Path:
    """Şablonu yazar. Dosya varsa ve zorla=False ise FileExistsError fırlatır."""
    yol = Path(yol)
    if yol.exists() and not zorla:
        raise FileExistsError(f"{yol} zaten var. Üzerine yazmak için --zorla ekleyin.")
    yol.parent.mkdir(parents=True, exist_ok=True)
    yol.write_text(SABLON.format(dosya_adi=yol.name), encoding="utf-8")
    return yol
