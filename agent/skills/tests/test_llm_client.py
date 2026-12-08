"""Contributors: Feki Aya (3BIS2); Ben Hamouda Fatma (3BIS2); Kebayer Takwa (3BIS2); Almia Nour (3BIS1); Tasnim Hsan (3BIS1)"""

import pytest

from agent import llm_client


def test_groq_intent_extraction_uses_validated_json(monkeypatch):
    monkeypatch.setenv("AGENT_LLM_PROVIDER", "groq")
    monkeypatch.setenv("GROQ_API_KEY", "gsk_test_value")

    class Response:
        def raise_for_status(self):
            pass

        @staticmethod
        def json():
            return {
                "choices": [
                    {
                        "message": {
                            "content": (
                                '{"governorate":"Gafsa",'
                                '"intent_type":"URGENT_QUOTA_AND_ANOMALY_CHECK",'
                                '"requested_units":3200}'
                            )
                        }
                    }
                ]
            }

    monkeypatch.setattr(llm_client.requests, "post", lambda *args, **kwargs: Response())
    result = llm_client.extract_darja_intent("Urgent, el sondage fi Gafsa")

    assert result["governorate"] == "Gafsa"
    assert result["requested_units"] == 3200
    assert result["llm_provider"] == "groq"


def test_invalid_llm_output_falls_back_to_rule_based_skill(monkeypatch):
    monkeypatch.setenv("AGENT_LLM_PROVIDER", "groq")
    monkeypatch.setenv("GROQ_API_KEY", "gsk_test_value")

    def invalid_response(*args, **kwargs):
        raise llm_client.requests.Timeout("temporary failure")

    monkeypatch.setattr(llm_client.requests, "post", invalid_response)
    result = llm_client.extract_darja_intent(
        "Urgent, habtet el sondage fi Sidi Bouzid"
    )

    assert result["governorate"] == "Sidi_Bouzid"
    assert result["llm_provider"] == "rule_based_fallback"


def test_unknown_provider_is_rejected(monkeypatch):
    monkeypatch.setenv("AGENT_LLM_PROVIDER", "unsupported")

    with pytest.raises(ValueError, match="AGENT_LLM_PROVIDER"):
        llm_client.extract_darja_intent("Nheb naaref el ma")


def test_groq_whisper_transcribes_audio(monkeypatch):
    monkeypatch.setenv("GROQ_API_KEY", "gsk_test_value")

    class Response:
        def raise_for_status(self):
            pass

        @staticmethod
        def json():
            return {"text": "Urgent, el sondage fi Gafsa"}

    requests = []
    monkeypatch.setattr(
        llm_client.requests,
        "post",
        lambda *args, **kwargs: requests.append((args, kwargs)) or Response(),
    )
    transcript = llm_client.transcribe_darja_audio(b"wav-bytes", "sample.wav")

    assert transcript == "Urgent, el sondage fi Gafsa"
    assert requests[0][1]["data"]["model"] == "whisper-large-v3-turbo"
    assert requests[0][1]["files"]["file"][1] == b"wav-bytes"
