"""Gemini SDK yanıtının doğru çözümlendiğini, ağa çıkmadan test eder."""

from google.genai import types

from geopusula.providers.gemini import cevaptan_donustur


def test_aramali_yanit_cozumlenir():
    yanit = types.GenerateContentResponse.model_validate(
        {
            "candidates": [
                {
                    "content": {"role": "model", "parts": [{"text": "Lescon ve Nike önerilir."}]},
                    "grounding_metadata": {
                        "web_search_queries": ["uygun spor ayakkabı markaları"],
                        "grounding_chunks": [
                            {
                                "web": {
                                    "uri": "https://vertexaisearch.cloud.google.com/grounding-api-redirect/abc",
                                    "title": "lescon.com.tr",
                                }
                            },
                            {"web": {"uri": "https://www.ornek.com/yazi", "title": "Örnek yazı"}},
                        ],
                    },
                }
            ],
            "usage_metadata": {"prompt_token_count": 50, "candidates_token_count": 120, "thoughts_token_count": 30},
        }
    )
    c = cevaptan_donustur(yanit, 900)
    assert c.metin == "Lescon ve Nike önerilir."
    assert c.arama_sorgulari == ["uygun spor ayakkabı markaları"]
    assert [k.alan_adi for k in c.kaynaklar] == ["lescon.com.tr", "ornek.com"]
    assert c.girdi_token == 50 and c.cikti_token == 150 and c.sure_ms == 900


def test_aramasiz_yanit():
    yanit = types.GenerateContentResponse.model_validate(
        {
            "candidates": [{"content": {"role": "model", "parts": [{"text": "Kinetix"}]}}],
            "usage_metadata": {"prompt_token_count": 10, "candidates_token_count": 5},
        }
    )
    c = cevaptan_donustur(yanit)
    assert c.metin == "Kinetix" and c.kaynaklar == [] and c.arama_sorgulari == []
