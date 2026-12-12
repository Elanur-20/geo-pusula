# 🧭 GEO Pusula

![testler](https://github.com/Elanur-20/geo-pusula/actions/workflows/test.yml/badge.svg)

**Yapay zekâ cevaplarında marka görünürlüğü ölçer.**
Bir markanın ChatGPT, Gemini gibi yapay zekâ asistanlarının cevaplarında ne kadar sık, hangi sırada ve hangi rakiplerle birlikte anıldığını ölçer; sonucu tek dosyalık, görsel bir HTML rapora dönüştürür.

> *Measures how often a brand is mentioned in AI assistant answers (Generative Engine Optimization). Turkish-first CLI built on the Gemini API.*

![Demo rapor](docs/demo-rapor.png)
<sub>Ekran görüntüsü **demo modunda sahte verilerle** üretilmiştir; gerçek ölçüm sonucu değildir.</sub>

---

## Neden?

Tüketiciler ürün araştırırken giderek daha çok yapay zekâya soru soruyor. "Uygun fiyatlı spor ayakkabı markaları hangileri?" sorusunun cevabında adı geçmeyen marka, kullanıcının kısa listesine giremiyor. Bu alana **GEO (Generative Engine Optimization)** deniyor ([Aggarwal vd., KDD 2024](https://arxiv.org/abs/2311.09735)).

Yapay zekâ cevapları her seferinde değişebildiği için görünürlük tek bir soruyla değil, **çok sayıda sorunun tekrar tekrar sorulmasıyla, oran olarak** ölçülmelidir. GEO Pusula bunu otomatikleştirir.

## Özellikler

- 🇹🇷 **Türkçe sorularla ölçüm** ve Türkçe karakterlere duyarlı marka eşleştirme (`NIKE = Nike = nıke`, `Nike'ın` eşleşir)
- 🔁 Her soruyu **birden çok kez** sorup oran hesaplama
- 📊 **Metrikler:** görünürlük oranı, ortalama sıra, ilk sırada anılma, ses payı, soru bazında ısı haritası
- 🔎 **İki mod:** model bilgisi (ücretsiz) veya Google aramalı cevap (kaynak siteleri de raporlar)
- 💰 **Gerçek maliyet hesabı:** kullanılan token ve arama sayısından sorgu başı maliyet
- 🗄️ Tüm cevaplar **SQLite** veritabanında saklanır; rapor istenildiği zaman yeniden üretilir
- 🧪 API anahtarı olmadan denemek için **demo modu**, birim ve uçtan uca testler

## Kurulum (Windows)

Python 3.10 veya üstü gerekir.

```powershell
git clone https://github.com/Elanur-20/geo-pusula.git
cd geo-pusula
py -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
```

<details><summary>macOS / Linux</summary>

```bash
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
```
</details>

## 1. Önce demo ile dene (API anahtarı gerekmez)

```powershell
python -m geopusula demo --ac
```

Sahte cevaplarla bir ölçüm yapar ve raporu tarayıcıda açar. Rapor `cikti/spor-ayakkabi-ornegi-demo/rapor.html` içindedir. **Demo sonuçları gerçek değildir.**

## 2. Gemini API anahtarı al

1. [Google AI Studio → API Keys](https://aistudio.google.com/apikey) sayfasına Google hesabınla gir.
2. **Create API key** ile anahtar oluştur.
3. Proje klasöründe `.env.example` dosyasını `.env` adıyla kopyala ve anahtarı yapıştır:

```
GEMINI_API_KEY=buraya_anahtarin
```

`.env` dosyası `.gitignore` içindedir; GitHub'a gönderilmez.

## 3. Gerçek ölçüm yap

```powershell
python -m geopusula olc -c config/ornek_spor_ayakkabi.yaml --ac
```

10 soru × 3 tekrar = 30 sorgu yapılır, sonra rapor açılır. Kısa bir deneme için:

```powershell
python -m geopusula olc -c config/ornek_spor_ayakkabi.yaml --tekrar 1
```

### Google aramalı mod

```powershell
python -m geopusula olc -c config/ornek_spor_ayakkabi.yaml --arama --ac
```

Cevaplar güncel Google sonuçlarına dayanır ve hangi sitelerin kaynak gösterildiği raporlanır. Bu özellik **ücretsiz katmanda yoktur**; Google Cloud projesinde faturalandırmanın açık olması gerekir. Ücretli katmanda ayda 5.000 arama ücretsizdir, sonrası 1.000 arama için 14 $'dır ([Gemini API fiyatları](https://ai.google.dev/gemini-api/docs/pricing)).

## Kendi ölçümünü tanımla

`config/ornek_spor_ayakkabi.yaml` dosyasını kopyala ve düzenle:

```yaml
proje: Benim Markam
marka:
  ad: Markam
  takma_adlar: [Markam Store]
  alan_adi: markam.com
rakipler:
  - ad: Rakip A
  - ad: Rakip B
sorular:
  - İstanbul'da uygun fiyatlı ... markaları hangileri?
model: gemini-3.1-flash-lite
tekrar: 3
arama: false
bekleme_saniye: 4
```

**İpucu:** Soruların içinde marka adı geçmesin. "Markam iyi mi?" yerine "... için hangi markayı önerirsin?" gibi kategori soruları sor; aksi hâlde görünürlük yapay olarak yükselir.

## Metrikler

| Metrik | Tanım |
|---|---|
| Görünürlük | Markanın en az bir kez anıldığı cevapların oranı |
| Ortalama sıra | Anıldığı cevaplarda kaçıncı marka olarak anıldığı (1 = ilk) |
| İlk sırada anılma | Cevapta ilk sayılan marka olma oranı |
| Ses payı | Tüm marka anılmaları içindeki payı |
| Sitesi kaynak gösterildi | Aramalı modda markanın sitesinin kaynak olarak gösterildiği cevap sayısı |

## Çıktılar

`cikti/<proje-adı>/` klasöründe:

- `rapor.html` — görsel rapor (internet bağlantısı gerektirmez)
- `marka_ozeti.csv`, `soru_matrisi.csv` — Excel'de açılabilir tablolar
- `olcumler.db` — tüm ham cevaplar (SQLite)

Son ölçümden raporu yeniden üretmek için:

```powershell
python -m geopusula rapor -c config/ornek_spor_ayakkabi.yaml --ac
```

## Sorun giderme

- **429 / kota hatası:** Ücretsiz katmanın dakika başına istek sınırı vardır. Araç otomatik olarak bekleyip tekrar dener; sık görürsen yapılandırmada `bekleme_saniye` değerini artır.
- **Model bulunamadı (404):** Model adları zamanla değişir. [Model listesinden](https://ai.google.dev/gemini-api/docs/models) güncel adı alıp `model:` alanına yaz.
- **`GEMINI_API_KEY bulunamadı`:** `.env` dosyasının proje kök klasöründe olduğundan emin ol.

## Proje yapısı

```
geopusula/
├── cli.py            # komut satırı (demo / olc / rapor)
├── config.py         # YAML yapılandırma
├── analyzer.py       # marka eşleştirme ve metrikler
├── cost.py           # maliyet hesabı
├── report.py         # HTML ve CSV rapor
├── storage.py        # SQLite
└── providers/
    ├── gemini.py     # Google Gemini API
    └── demo.py       # sahte veri (test için)
config/               # örnek ölçüm tanımları
tests/                # pytest testleri
```

## Testler

```powershell
pip install pytest
python -m pytest
```

## Sınırlılıklar ve yol haritası

- Şu an yalnızca Gemini destekleniyor. OpenAI ve Perplexity sağlayıcıları `providers/` altına aynı arayüzle eklenebilir.
- Marka eşleştirme kesme işaretsiz ekleri ("Nikeler") yakalamaz.
- Model bilgisi modunda sonuçlar modelin eğitim verisini yansıtır; güncel durumu görmek için aramalı mod kullanılmalıdır.
- Planlanan: zaman içinde trend grafiği, duygu (olumlu/olumsuz) analizi, çoklu sağlayıcı karşılaştırması.

## Proje bağlamı

Bu araç, Beykoz Üniversitesi Bilgisayar Mühendisliği *Engineering Design Project and Management* dersi kapsamında hazırlanan "Yapay Zekâ Görünürlüğü (GEO) Danışmanlığı" iş planının ölçüm aracı prototipi olarak geliştirilmiştir.

## Lisans

[MIT](LICENSE) © 2026 Elanur Ayşe Büyükgöz
