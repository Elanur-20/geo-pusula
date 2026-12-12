# Contributing

Thanks for your interest in GEO Pusula! Issues and pull requests are welcome.

## Setup

```bash
git clone https://github.com/Elanur-20/geo-pusula
cd geo-pusula
python -m venv .venv && source .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install -e ".[dev]"
```

## Before you open a pull request

```bash
pytest
ruff check .
ruff format --check .
```

- Tests must never call a real API. Use fake providers or recorded responses (`tests/fixtures/`).
  Live tests are marked `@pytest.mark.canli` and are skipped by default.
- Every new feature needs at least one test.
- Identifiers in the code are Turkish (`analiz_et`, `Saglayici`, `gorunurluk`); please keep new code consistent.
- Never commit `.env`, API keys, `*.db` files or the `cikti/` folder.
- Database schema changes need a backward-compatible migration in `Depo` (`storage.py`).

## Adding a provider

Planned for v0.2.0 (see the roadmap in `PLAN.md`, Task 4.2). In short:

1. Add `geopusula/providers/<name>.py` implementing `Saglayici.sor(soru) -> Cevap`
   (text, sources, search queries, input/output tokens, duration).
2. Read the provider's current official documentation for parameter names, model names and prices; do not guess.
   Put the URL and access date in a comment at the top of the file.
3. Write a pure `cevaptan_donustur`-style function and test it against a saved JSON response in `tests/fixtures/`
   (no keys or personal data in fixtures). See `tests/test_gemini_parse.py`.
4. Make the SDK an optional dependency in `pyproject.toml` and show a clear install hint if it is missing.
