# Changelog

All notable changes to this project are documented here.
The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/) and the project uses
[Semantic Versioning](https://semver.org/).

## [Unreleased]

## [0.2.0] - 2026-12-12

### Added

- `geo-pusula trend -c config`: visibility over time across completed runs with the same question set.
  Line chart (measured brand highlighted with a 95% confidence band, hover details), table per run and a
  "change" row for the last two runs, marked "anlamlı değil" when the intervals overlap. Different providers,
  models or modes are separate series. Older runs without a config digest are matched by their question set;
  `--tum-olcumler` also shows runs with a different question set. Writes `trend.html` and `trend.csv`.
- More providers: OpenAI (Responses API, `web_search`), Perplexity (Agent API, `perplexity/sonar` + `web_search`)
  and Anthropic (Messages API, `claude-opus-5-5`, `web_search_20260318`). SDKs are optional extras
  (`[openai]`, `[perplexity]`, `[anthropic]`, `[tum]`) with a clear install hint when missing.
- `saglayicilar:` list in the config, each with its own model and prices. Configs with a top-level `model:`/`fiyat:`
  are read as a single Gemini provider.
- Report: brand × provider heat map and cost per provider; `saglayici_ozeti.csv`; per-provider block in `analiz.json`.
- `olc --saglayici AD` runs one provider only. `--devam`, `--dry-run` and the budget limit work per provider.
- Shared retry helper for 429/5xx and connection errors (`providers/yeniden_dene.py`).
- Live smoke tests marked `canli`, skipped by default (`pytest -m canli`).
- Citation analysis (search mode): full list of cited sites with type (brand site, competitor site, other),
  each brand's own-site citations, and short data-based insights in the report; `kaynak_alanlari.csv` and
  `kaynak_analizi` in `analiz.json`. In model-knowledge mode the section shows a note instead.
- `geo-pusula sorular --kategori ...`: brand-free question suggestions as YAML from Turkish templates, no API call.

### Changed

- The answer table stores provider, model and billed search count per answer (backward-compatible migration;
  older answers take the values of their run). Trend series are split by the provider and model of each answer.
- `geo-pusula init` writes the new `saglayicilar:` form.

## [0.1.0] - 2026-12-12

First public release.

### Added

- `geo-pusula` command (`pip install`), `--version`; `python -m geopusula` keeps working.
- `geo-pusula init [file] [--zorla]`: annotated config template.
- `geo-pusula demo` works without `-c`, using the example config bundled in the package.
- 95% Wilson confidence intervals for visibility (and first mention): in the summary card, as error bars,
  as a table column, in CSV (`gorunurluk_alt`, `gorunurluk_ust`) and in JSON.
- `olc --dry-run`: query count, estimated tokens, searches and cost without calling the API.
- `olc --max-maliyet USD` / `max_maliyet_usd`: budget limit that stops cleanly and keeps the answers.
- Confirmation prompt when the estimated cost is above $1; `--evet` skips it.
- `olc --devam`: resume an interrupted run (Ctrl+C, API error, budget limit) without repeating answers.
- Brand matching options: `haric_tut` (phrases to ignore) and `buyuk_harf_duyarli` (uppercase-only matches).
- Report: measurement imprint (provider, model, mode, date, questions × repeats, version), highlighted brand
  mentions in sample answers, warning for incomplete runs, print-friendly styles.
- `analiz.json` export with all metrics and confidence intervals.
- Config validation with clear messages (field name and what was expected) and a warning when a question
  contains a brand name.
- CI on Python 3.10–3.13 (Ubuntu) and 3.12 (Windows) with ruff and coverage.

### Changed

- Packaging moved to `pyproject.toml`; `requirements.txt` is kept for reference.
- Outputs are written to `./cikti/` in the working directory instead of next to the package.
- `.env` is looked up in the working directory first, then the repository root; existing environment
  variables are never overwritten.
- At least one competitor is now required in the config.
- SQLite schema gained `durum`, `proje`, `config_ozet` and `surum` columns; older databases are migrated
  automatically and their runs count as complete.

### Security

- Removed a real API key that was present in `.env.example`.

[Unreleased]: https://github.com/Elanur-20/geo-pusula/compare/v0.2.0...HEAD
[0.2.0]: https://github.com/Elanur-20/geo-pusula/compare/v0.1.0...v0.2.0
[0.1.0]: https://github.com/Elanur-20/geo-pusula/releases/tag/v0.1.0
