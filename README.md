# 🧭 GEO Pusula

[![tests](https://github.com/Elanur-20/geo-pusula/actions/workflows/test.yml/badge.svg)](https://github.com/Elanur-20/geo-pusula/actions/workflows/test.yml)
[![license: MIT](https://img.shields.io/badge/license-MIT-blue.svg)](LICENSE)
![python](https://img.shields.io/badge/python-3.10%2B-blue.svg)

**GEO Pusula measures how often brands appear in AI assistant answers — with first-class support for Turkish prompts.**

It asks an AI assistant the questions your customers ask, repeats each one several times, and turns the answers
into a single-file HTML report: which brands get mentioned, in what order, how often, and how sure we can be.

> 🇹🇷 Türkçe özet için: [Türkçe](#türkçe)

---

## Why?

People increasingly research products by asking AI assistants instead of search engines. A brand that does not
appear in the answer to *"Which affordable running shoe brands should I look at?"* never makes the shortlist.
Optimising for this is called **GEO — Generative Engine Optimization**
([Aggarwal et al., KDD 2024](https://arxiv.org/abs/2311.09735)), but most brands cannot even measure where they stand.
AI answers are probabilistic, so a single question proves nothing: visibility has to be measured as a **rate over
many questions asked repeatedly**, with an honest margin of error. GEO Pusula automates exactly that.

## Example result

A real measurement, not demo data: **10 December 2026, model `gemini-3.1-flash-lite`, model-knowledge mode
(search off), 10 questions × 3 repeats = 30 answers.** Brand: Lescon; competitors: Kinetix, Nike, Adidas, Skechers, Hummel.

**[Live example report →](https://elanur-20.github.io/geo-pusula/)** (the full HTML report, including the raw answers)

![Summary of the real measurement](docs/gercek-olcum-ozet.png)
<sub>Summary cards and visibility chart. Lines show 95% confidence intervals.</sub>

![Question × brand heat map](docs/gercek-olcum-isi-haritasi.png)
<sub>Share of answers to each question that mention each brand.</sub>

What it found:

- **Lescon appears in 13.3% of answers (95% CI 5.3–29.7%)**, the lowest of the six brands; Adidas and Skechers reach 53.3%.
- Lescon is mentioned in only **2 of 10 questions**: always when asked about *domestic* (Turkish) brands, and in a third
  of the answers to one general question. In the other 8 questions it never appears.
- When Lescon *is* mentioned, it comes **first** (average rank 1.0) — the problem is being remembered, not being ranked.

The whole run cost **$0.0135** at paid-tier prices ($0.00045 per query) and ran for free on the free tier.

## Quick start

```bash
pip install git+https://github.com/Elanur-20/geo-pusula
geo-pusula demo --ac          # try it without an API key (fake data, clearly labelled)
geo-pusula init markam.yaml   # create your own annotated config
```

Then get a key and measure:

1. Open [Google AI Studio → API keys](https://aistudio.google.com/apikey) and create a key.
2. Put it in a `.env` file in your working folder: `GEMINI_API_KEY=...` (or set the environment variable).
3. See what it will cost, then run it:

```bash
geo-pusula olc -c markam.yaml --dry-run   # no API calls: query count, tokens, estimated cost
geo-pusula olc -c markam.yaml --ac        # real measurement, opens the report when done
```

Output goes to `./cikti/<project-name>/`: `rapor.html`, `marka_ozeti.csv`, `soru_matrisi.csv`, `analiz.json`
and `olcumler.db` (every raw answer, SQLite).

### More providers

Ask the same questions to several assistants and compare them side by side. Install the SDKs you need and add each
key to `.env`:

```bash
pip install "geo-pusula[tum] @ git+https://github.com/Elanur-20/geo-pusula"   # or [openai], [perplexity], [anthropic]
```

```yaml
saglayicilar:
  - gemini                      # GEMINI_API_KEY
  - ad: openai                  # OPENAI_API_KEY      default model gpt-6-luna
  - ad: perplexity              # PERPLEXITY_API_KEY  default model perplexity/sonar (Agent API)
  - ad: anthropic               # ANTHROPIC_API_KEY or `ant auth login`; default model claude-opus-5-5
    model: claude-opus-5-5
    fiyat: {girdi_1m_token: 4, cikti_1m_token: 20, arama_1000_sorgu: 10}
```

The report then adds a brand × provider heat map and the cost per provider. `--saglayici openai` runs one provider
only. Old configs with a top-level `model:` keep working: they are read as a single Gemini provider.

## Metrics

| Metric | Meaning |
|---|---|
| **Visibility** (görünürlük) | Share of answers that mention the brand at least once. |
| **95% confidence interval** | Wilson score interval for visibility; shows how much the rate could move with a different sample. |
| **Average rank** (ortalama sıra) | When mentioned, the brand's position among brands in the answer (1 = first). |
| **First mention** (ilk sırada) | Share of answers in which the brand is the first brand named. |
| **Share of voice** (ses payı) | The brand's share of all brand mentions. |
| **Cited as source** (kaynak gösterilme) | Search mode only: answers that cite the brand's own website. |

Brand matching understands Turkish: `NIKE = Nike = nıke`, `Nike'ın` matches, `Nikeler` does not. Each brand can have
aliases (`takma_adlar`), phrases to ignore (`haric_tut`, e.g. "puma hayvanı") and an uppercase-only option
(`buyuk_harf_duyarli`) for brands that are also ordinary words.

## Modes and cost

- **Model-knowledge mode** (`arama: false`, default): answers come from the model's training data. Works on the
  Gemini free tier.
- **Search mode** (`arama: true` or `--arama`): answers are grounded in live web results and the report lists the
  cited sites. Closer to what real users see. Gemini needs billing enabled (Google currently lists 5,000 free
  searches per month, then $14 per 1,000). OpenAI and Anthropic charge $10 and Perplexity $2.50 per 1,000 searches,
  plus tokens. Search results are taken from the answer's citations (OpenAI, Anthropic), the grounding sources
  (Gemini) or the search results (Perplexity).

Example: the first real measurement (30 queries, search off) used 1,647 input and 8,733 output tokens —
**$0.0135** at paid-tier prices.

Keep costs under control:

- `--dry-run` estimates query count, tokens, searches and cost **without calling the API**. It uses the average of your
  last real measurement with the same model and mode, or the defaults in the config.
- `--max-maliyet 0.50` (or `max_maliyet_usd` in the config) stops cleanly before the budget would be exceeded,
  keeps the answers collected so far and marks the run as incomplete. Continue later with `--devam`.
- If the estimate is above $1 the tool asks before starting (`--evet` skips the question, for scripts).

Prices change. Unit prices live in the config (`fiyat:` under each provider); the code only holds defaults —
check the provider's pricing page ([Gemini](https://ai.google.dev/gemini-api/docs/pricing),
[OpenAI](https://developers.openai.com/api/docs/pricing),
[Perplexity](https://docs.perplexity.ai/docs/getting-started/pricing),
[Anthropic](https://platform.claude.com/docs/en/about-claude/pricing)) and update them.

## Command reference

| Command | What it does |
|---|---|
| `geo-pusula demo [-c config] [--ac]` | Runs the whole pipeline with a fake provider. No API key needed. Uses the bundled example config if `-c` is omitted. |
| `geo-pusula init [file] [--zorla]` | Writes an annotated config template (default `markam.yaml`). Never overwrites without `--zorla`. |
| `geo-pusula olc -c config` | Runs a real measurement with the configured providers and writes the report. |
| &nbsp;&nbsp;`--dry-run` | Estimate only; no API calls, no files. |
| &nbsp;&nbsp;`--max-maliyet USD` | Budget limit for this run. |
| &nbsp;&nbsp;`--evet` | Do not ask for confirmation above $1. |
| &nbsp;&nbsp;`--devam` | Finish the last incomplete run with the same questions and brands; asks only the missing ones. |
| &nbsp;&nbsp;`--saglayici AD` | Measure with one provider only (`gemini`, `openai`, `perplexity`, `anthropic`). |
| &nbsp;&nbsp;`--arama`, `--model M`, `--tekrar N` | Override search mode, model (single provider) or repeats from the config. |
| &nbsp;&nbsp;`--ac` | Open the report in the browser. |
| `geo-pusula rapor -c config [--demo] [--ac]` | Rebuilds the report from the latest stored measurement. |
| `geo-pusula trend -c config [--tum-olcumler] [--ac]` | Visibility over time across completed runs with the same questions: line chart with confidence band, table and the change between the last two runs (`trend.html`, `trend.csv`). Different providers, models or modes are kept as separate series. |
| `geo-pusula sorular --kategori K [--sayi N] [-c config] [--cikti dosya]` | Prints brand-free consumer questions for a category as YAML, from built-in Turkish templates (no API call). With `-c`, questions already in the config are skipped and brand names are flagged. |
| `geo-pusula --version` | Prints the version. |

`python -m geopusula ...` works the same way.

## Architecture

```mermaid
flowchart LR
  A[YAML config] --> B[Sağlayıcılar: Gemini / OpenAI / Perplexity / Anthropic / Demo]
  B --> C[(SQLite)]
  C --> D[Analiz: metrikler + güven aralığı]
  D --> E[HTML rapor / CSV / JSON]
```

| Module | Role |
|---|---|
| `config.py` | Reads and validates the YAML config (clear errors, warnings for brand names in questions). |
| `providers/` | `gemini.py`, `openai_saglayici.py` (Responses API), `perplexity.py` (Agent API), `anthropic_saglayici.py` (Messages API), `demo.py` (fake answers); shared retry on 429/5xx in `yeniden_dene.py`. |
| `storage.py` | SQLite storage with backward-compatible migrations. |
| `analyzer.py`, `istatistik.py` | Brand matching, metrics, Wilson intervals. |
| `cost.py` | Actual cost, per-answer cost and pre-run estimates. |
| `report.py` | Single-file HTML report (inline SVG, print-friendly), CSV and JSON. |

## Limitations

- AI answers vary. Results depend on the moment of measurement, the model and the mode; treat them as a snapshot.
- Model-knowledge mode can differ from what real users see in a chat app; search mode is more realistic.
- With small samples the confidence intervals are wide. The intervals also assume repeats are independent; repeats of
  the same question tend to be similar, so the real uncertainty can be larger.
- API answers can differ from the consumer apps (ChatGPT, Perplexity, Claude.ai), which add their own system prompts,
  memory and tools. All providers here get the same short system prompt.
- This is a measurement tool. It does not guarantee any outcome.

## Ethics and terms of use

- GEO Pusula only uses **official APIs**. It does not scrape chat interfaces.
- You are responsible for following the terms of use of the provider you call.
- The example measurement uses real brand names **only to demonstrate the method**. It is not an assessment of
  those brands or their products.

## Roadmap (v0.2.0)


## Development

```bash
git clone https://github.com/Elanur-20/geo-pusula
cd geo-pusula
pip install -e ".[dev]"
pytest
ruff check . && ruff format --check .
```

Tests never call a real API.

---

## Türkçe

**GEO Pusula, bir markanın yapay zekâ asistanlarının cevaplarında ne kadar sık, hangi sırada ve hangi rakiplerle
birlikte anıldığını ölçer.** Tüketicinin soracağı kategori sorularını yapay zekâya tekrar tekrar sorar ve sonucu
güven aralıklarıyla birlikte tek dosyalık bir HTML rapora dönüştürür.

[Canlı örnek rapor →](https://elanur-20.github.io/geo-pusula/)

Yukarıdaki örnek gerçek bir ölçümdür (10 Aralık 2026, gemini-3.1-flash-lite, arama kapalı, 30 cevap). Lescon
cevapların %13,3'ünde (%95 güven aralığı %5,3–29,7) anılıyor. Bu oran altı marka arasında en düşüğü. Lescon yalnızca
"yerli marka" sorulunca her seferinde anılıyor, 10 sorunun 8'inde hiç geçmiyor. Anıldığında ise hep ilk sırada.

### Hızlı başlangıç

```bash
pip install git+https://github.com/Elanur-20/geo-pusula
geo-pusula demo --ac          # API anahtarı olmadan dene (sahte veri)
geo-pusula init markam.yaml   # kendi ölçümünü hazırla
geo-pusula olc -c markam.yaml --dry-run   # API çağırmadan tahmini maliyet
geo-pusula olc -c markam.yaml --ac        # gerçek ölçüm
```

API anahtarı: [Google AI Studio → API Keys](https://aistudio.google.com/apikey) sayfasından oluştur ve çalıştığın
klasördeki `.env` dosyasına `GEMINI_API_KEY=...` olarak yaz. `.env` dosyası `.gitignore` içindedir; GitHub'a gönderilmez.

**İpucu:** Sorularda marka adı geçmesin. "Markam iyi mi?" yerine "... için hangi markayı önerirsin?" gibi kategori
soruları sor; aksi hâlde görünürlük yapay olarak yükselir. Araç bu durumda uyarı verir.

### Windows kurulumu

Python 3.10 veya üstü gerekir ([python.org](https://www.python.org/downloads/); kurulumda *Add python.exe to PATH*
kutusunu işaretle).

```powershell
py -m venv .venv
.venv\Scripts\activate
pip install git+https://github.com/Elanur-20/geo-pusula
geo-pusula demo --ac
```

- PowerShell `activate` betiğini engellerse: `Set-ExecutionPolicy -Scope CurrentUser RemoteSigned`
- `geo-pusula` komutu bulunamazsa sanal ortamın etkin olduğundan emin ol ya da `python -m geopusula demo` kullan.
- Eski `cmd` pencerelerinde Türkçe karakterler bozuk görünürse `chcp 65001` çalıştır ya da Windows Terminal kullan.

### Sorun giderme

- **429 / kota hatası:** Ücretsiz katmanın dakika başına istek sınırı vardır. Araç otomatik olarak bekleyip tekrar
  dener; sık görürsen yapılandırmada `bekleme_saniye` değerini artır. Ölçüm yarıda kaldıysa `--devam` ile sürdür.
- **Model bulunamadı (404):** Model adları zamanla değişir. [Model listesinden](https://ai.google.dev/gemini-api/docs/models)
  güncel adı alıp `model:` alanına yaz.
- **`GEMINI_API_KEY bulunamadı`:** `.env` dosyası komutu çalıştırdığın klasörde olmalı (ya da ortam değişkeni tanımlı olmalı).
  Diğer sağlayıcılar için de aynısı: `OPENAI_API_KEY`, `PERPLEXITY_API_KEY`, `ANTHROPIC_API_KEY`.
- **`'openai' paketi yüklü değil`:** Mesajdaki komutla kur, ör. `pip install "geo-pusula[openai]"`.
- **Yapılandırma hatası:** Mesaj hangi alanın hatalı olduğunu ve ne beklendiğini söyler. Sıfırdan başlamak için
  `geo-pusula init yeni.yaml`.

### Aramalı mod

`--arama` ile cevaplar güncel Google sonuçlarına dayanır ve kaynak gösterilen siteler raporlanır. Bu mod
**ücretsiz katmanda yoktur**; Google Cloud projesinde faturalandırma açık olmalıdır. Önce `--dry-run` ile maliyete bak,
gerekirse `--max-maliyet` ile bütçe sınırı koy.

### Birden çok asistan

Aynı soruları ChatGPT (OpenAI), Perplexity ve Claude'a (Anthropic) da sorup yan yana karşılaştırabilirsin.
Yapılandırmaya `saglayicilar:` listesini ekle (bkz. `geo-pusula init`), SDK'ları `pip install "geo-pusula[tum]"` ile
kur ve anahtarları `.env` dosyasına yaz. Rapor, marka × sağlayıcı ısı haritası ve sağlayıcı başına maliyet gösterir.
Yalnız birini çalıştırmak için `--saglayici openai`.

---

## License and author

[MIT](LICENSE) © 2026 Elanur Ayşe Büyükgöz

Developed for the *Engineering Design Project and Management* course at Beykoz University, as the measurement tool
for a GEO (AI visibility) consulting business plan.
