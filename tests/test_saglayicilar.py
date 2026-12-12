"""Görev 4.2: OpenAI, Perplexity ve Anthropic sağlayıcıları (gerçek API çağrılmaz)."""

import json
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

from geopusula.providers import anthropic_saglayici, openai_saglayici, perplexity
from geopusula.providers.base import Cevap, sozluk
from geopusula.providers.yeniden_dene import gecici_mi, yeniden_dene

FIXTURES = Path(__file__).parent / "fixtures"


def _oku(ad):
    return json.loads((FIXTURES / ad).read_text(encoding="utf-8"))


# --- ayrıştırıcılar ---


def test_openai_ayristirma():
    c = openai_saglayici.cevaptan_donustur(_oku("openai_web_search.json"), sure_ms=900)
    assert c.metin.startswith("Koşu için Nike ve Lescon")
    assert [k.alan_adi for k in c.kaynaklar] == ["ornek-karsilastirma.com", "ornek-forum.com"]  # tekrar yok
    assert c.arama_sorgulari == ["en iyi koşu ayakkabısı markaları 2026", "uygun fiyatlı koşu ayakkabısı"]
    assert c.arama_sayisi == 2 and c.faturali_arama == 2  # open_page arama sayılmaz
    assert (c.girdi_token, c.cikti_token, c.sure_ms, c.model) == (9120, 412, 900, "gpt-6-luna")


def test_openai_aramasiz_cevap():
    d = {"output": [{"type": "message", "content": [{"type": "output_text", "text": "Nike."}]}], "usage": {}}
    c = openai_saglayici.cevaptan_donustur(d)
    assert c.metin == "Nike." and c.kaynaklar == [] and c.faturali_arama == 0


def test_perplexity_ayristirma():
    c = perplexity.cevaptan_donustur(_oku("perplexity_web_search.json"))
    assert c.metin == "Lescon ve Adidas iyi seçeneklerdir [1][2]."
    assert [k.alan_adi for k in c.kaynaklar] == ["ornek-haber.com.tr", "ornek-blog.net"]
    assert len(c.arama_sorgulari) == 2
    assert c.faturali_arama == 1  # iki sorgu tek arama çağrısında; fatura çağrı başına
    assert (c.girdi_token, c.cikti_token, c.model) == (1200, 300, "perplexity/sonar")


def test_perplexity_kullanim_yoksa_arama_ciktisi_sayilir():
    d = _oku("perplexity_web_search.json")
    del d["usage"]
    assert perplexity.cevaptan_donustur(d).faturali_arama == 1


def test_anthropic_ayristirma():
    c = anthropic_saglayici.cevaptan_donustur(_oku("anthropic_web_search.json"))
    assert c.metin == "Güncel önerilere bakıyorum.Nike ve Lescon öne çıkıyor."
    # Atıf varsa yalnız atıf yapılan kaynaklar alınır; hatalı arama sonucu (sözlük) atlanır.
    assert [k.url for k in c.kaynaklar] == ["https://www.ornek-karsilastirma.com/kosu"]
    assert c.arama_sorgulari == ["en iyi koşu ayakkabısı markaları", "Lescon koşu ayakkabısı yorum"]
    assert c.faturali_arama == 1  # hata veren arama faturalanmaz; sayı usage'dan
    assert (c.girdi_token, c.cikti_token, c.model) == (6039, 931, "claude-opus-5-5")


def test_anthropic_atif_yoksa_arama_sonuclari():
    d = _oku("anthropic_web_search.json")
    d["content"][-1].pop("citations")
    c = anthropic_saglayici.cevaptan_donustur(d)
    assert [k.alan_adi for k in c.kaynaklar] == ["ornek-karsilastirma.com", "ornek-pazaryeri.com"]


def test_anthropic_pause_turn_birlesir():
    ilk = {
        "content": [{"type": "server_tool_use", "name": "web_search", "input": {"query": "q1"}}],
        "usage": {"input_tokens": 100, "output_tokens": 10, "server_tool_use": {"web_search_requests": 1}},
    }
    son = _oku("anthropic_web_search.json")
    c = anthropic_saglayici.cevaptan_donustur([ilk, son])
    assert c.girdi_token == 6139 and c.cikti_token == 941 and c.faturali_arama == 2
    assert c.arama_sorgulari[0] == "q1"


def test_sozluk_pydantic_benzeri_nesne():
    class Nesne:
        def model_dump(self, mode):
            return {"a": mode}

    assert sozluk(Nesne()) == {"a": "json"} and sozluk({"b": 1}) == {"b": 1}
    with pytest.raises(TypeError):
        sozluk(42)


# --- istek gövdeleri (sahte istemciyle) ---


class _Kayit:
    def __init__(self, yanitlar):
        self.istekler, self.yanitlar = [], list(yanitlar)

    def create(self, **kw):
        self.istekler.append(kw)
        return self.yanitlar.pop(0)


def test_openai_istek_govdesi():
    s = object.__new__(openai_saglayici.OpenAISaglayici)
    kayit = _Kayit([_oku("openai_web_search.json")])
    s.client, s.model, s.arama, s.azami_deneme = SimpleNamespace(responses=kayit), "gpt-6-luna", True, 1
    c = s.sor("En iyi koşu ayakkabısı?")
    istek = kayit.istekler[0]
    assert istek["model"] == "gpt-6-luna" and istek["input"] == "En iyi koşu ayakkabısı?"
    assert istek["tools"] == [{"type": "web_search"}] and "Türkiye" in istek["instructions"]
    assert isinstance(c, Cevap) and c.faturali_arama == 2


def test_perplexity_aramasiz_arac_eklenmez():
    s = object.__new__(perplexity.PerplexitySaglayici)
    kayit = _Kayit([{"output": [], "output_text": "Nike.", "usage": {}}])
    s.client, s.model, s.arama, s.azami_deneme = SimpleNamespace(responses=kayit), "perplexity/sonar", False, 1
    c = s.sor("soru")
    assert "tools" not in kayit.istekler[0] and kayit.istekler[0]["model"] == "perplexity/sonar"
    assert c.metin == "Nike." and c.faturali_arama == 0


class _AnthropicYanit:
    def __init__(self, d):
        self.d, self.stop_reason, self.content = d, d["stop_reason"], d["content"]

    def model_dump(self, mode):
        return self.d


def test_anthropic_pause_turn_devam_istegi():
    duraklat = {
        "stop_reason": "pause_turn",
        "content": [{"type": "server_tool_use", "name": "web_search", "input": {"query": "q1"}}],
        "usage": {"input_tokens": 100, "output_tokens": 10, "server_tool_use": {"web_search_requests": 1}},
    }
    s = object.__new__(anthropic_saglayici.AnthropicSaglayici)
    kayit = _Kayit([_AnthropicYanit(duraklat), _AnthropicYanit(_oku("anthropic_web_search.json"))])
    s.client = SimpleNamespace(beta=SimpleNamespace(messages=kayit))
    s._anthropic = SimpleNamespace(AuthenticationError=type("AuthenticationError", (Exception,), {}))
    s.model, s.arama, s.azami_deneme, s.effort = "claude-opus-5-5", True, 1, "medium"
    c = s.sor("En iyi koşu ayakkabısı?")
    ilk, ikinci = kayit.istekler
    assert ilk["tools"][0]["type"] == "web_search_20260318" and ilk["tools"][0]["user_location"]["country"] == "TR"
    assert ilk["output_config"] == {"effort": "medium"} and ilk["fallbacks"] == "default"
    assert ilk["betas"] == ["server-side-fallback-2026-07-01"] and "thinking" not in ilk
    # Duraklatılan asistan içeriği değiştirilmeden geri gönderilir.
    assert ikinci["messages"][-1] == {"role": "assistant", "content": duraklat["content"]}
    assert c.faturali_arama == 2 and c.girdi_token == 6139


# --- yeniden deneme ---


class _Hata(Exception):
    def __init__(self, kod):
        super().__init__(f"HTTP {kod}")
        self.status_code = kod


def test_yeniden_dene_gecici_hatadan_sonra_basarir(capsys):
    beklemeler, sayac = [], iter([_Hata(429), _Hata(503), "tamam"])

    def islem():
        x = next(sayac)
        if isinstance(x, Exception):
            raise x
        return x

    assert yeniden_dene(islem, azami_deneme=5, uyu=beklemeler.append) == "tamam"
    assert beklemeler == [5.0, 10.0] and "API 429" in capsys.readouterr().out


def test_yeniden_dene_kalici_hatada_hemen_vazgecer():
    beklemeler = []

    def islem():
        raise _Hata(400)

    with pytest.raises(_Hata):
        yeniden_dene(islem, uyu=beklemeler.append)
    assert beklemeler == []


def test_yeniden_dene_deneme_hakki_biter():
    beklemeler = []

    def islem():
        raise _Hata(529)

    with pytest.raises(_Hata):
        yeniden_dene(islem, azami_deneme=3, uyu=beklemeler.append)
    assert len(beklemeler) == 2


def test_gecici_mi():
    APIConnectionError = type("APIConnectionError", (Exception,), {})  # noqa: N806
    GoogleHatasi = type("APIError", (Exception,), {"code": 503})  # noqa: N806
    assert gecici_mi(APIConnectionError()) and gecici_mi(GoogleHatasi()) and gecici_mi(_Hata(500))
    assert not gecici_mi(_Hata(401)) and not gecici_mi(ValueError())


# --- kurulum ve anahtar mesajları ---


@pytest.mark.parametrize(
    ("modul", "sinif", "paket", "ek"),
    [
        ("openai", openai_saglayici.OpenAISaglayici, "openai", "openai"),
        ("perplexity", perplexity.PerplexitySaglayici, "perplexityai", "perplexity"),
        ("anthropic", anthropic_saglayici.AnthropicSaglayici, "anthropic", "anthropic"),
    ],
)
def test_sdk_yoksa_kurulum_komutu(monkeypatch, modul, sinif, paket, ek):
    monkeypatch.setitem(sys.modules, modul, None)  # import edilemez
    with pytest.raises(SystemExit) as e:
        sinif("model")
    assert f'pip install "geo-pusula[{ek}]"' in str(e.value.code) and paket in str(e.value.code)


@pytest.mark.parametrize(
    ("modul", "sinif", "anahtar"),
    [
        ("openai", openai_saglayici.OpenAISaglayici, "OPENAI_API_KEY"),
        ("perplexity", perplexity.PerplexitySaglayici, "PERPLEXITY_API_KEY"),
    ],
)
def test_anahtar_yoksa_aciklayici_hata(monkeypatch, modul, sinif, anahtar):
    pytest.importorskip(modul)
    monkeypatch.delenv(anahtar, raising=False)
    with pytest.raises(SystemExit) as e:
        sinif("model")
    assert anahtar in str(e.value.code)
