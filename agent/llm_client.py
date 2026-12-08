"""Optional Groq/Ollama intent extraction with a deterministic skill fallback.

Contributors: Feki Aya (3BIS2); Ben Hamouda Fatma (3BIS2); Kebayer Takwa (3BIS2); Almia Nour (3BIS1); Tasnim Hsan (3BIS1)
"""

import json
import os
from pathlib import Path
from typing import Any

import requests

from agent.skills.tunisovereign_skills import DarjaDialectParserSkill


SUPPORTED_GOVERNORATES = {
    "Kasserine",
    "Sidi_Bouzid",
    "Gafsa",
    "Kairouan",
    "Tozeur",
    "Sfax",
    "Beja",
    "Tunis",
}


def _validate_intent(data: dict[str, Any], transcript: str) -> dict[str, Any]:
    governorate = str(data.get("governorate", "Kasserine")).replace(" ", "_")
    if governorate not in SUPPORTED_GOVERNORATES:
        raise ValueError("Unsupported governorate returned by LLM")
    requested_units = float(data["requested_units"])
    if not 0 < requested_units <= 100_000:
        raise ValueError("LLM requested_units is out of range")
    intent_type = str(data["intent_type"])
    if intent_type not in {"URGENT_QUOTA_AND_ANOMALY_CHECK", "ROUTINE_STATUS_QUERY"}:
        raise ValueError("Unsupported intent type returned by LLM")
    return {
        "skill": "DarjaDialectParserSkill",
        "detected_dialect": "ar-TN (Tunisian Darja)",
        "governorate": governorate,
        "intent_type": intent_type,
        "requested_units": requested_units,
        "raw_excerpt": transcript[:120],
    }


def _request_groq(transcript: str) -> dict[str, Any]:
    api_key = os.getenv("GROQ_API_KEY", "").strip()
    if not api_key or api_key.startswith("gsk_your_"):
        raise RuntimeError("Groq API key is not configured")
    response = requests.post(
        "https://api.groq.com/openai/v1/chat/completions",
        headers={"Authorization": f"Bearer {api_key}"},
        json={
            "model": os.getenv("GROQ_MODEL", "llama-3.3-70b-versatile"),
            "temperature": 0,
            "response_format": {"type": "json_object"},
            "messages": [
                {
                    "role": "system",
                    "content": (
                        "Extract a Tunisian Darja water request. Return only JSON "
                        "with governorate (one of Kasserine, Sidi_Bouzid, Gafsa, "
                        "Kairouan, Tozeur, Sfax, Beja, Tunis), intent_type "
                        "(URGENT_QUOTA_AND_ANOMALY_CHECK or ROUTINE_STATUS_QUERY), "
                        "and requested_units (number). Default to Kasserine and "
                        "1800 units for routine or 3200 for urgent requests."
                    ),
                },
                {"role": "user", "content": transcript},
            ],
        },
        timeout=12,
    )
    response.raise_for_status()
    content = response.json()["choices"][0]["message"]["content"]
    return json.loads(content)


def _request_ollama(transcript: str) -> dict[str, Any]:
    base_url = os.getenv("OLLAMA_BASE_URL", "http://localhost:11434").rstrip("/")
    response = requests.post(
        f"{base_url}/api/chat",
        json={
            "model": os.getenv("OLLAMA_MODEL", "llama3.3"),
            "stream": False,
            "format": "json",
            "messages": [
                {
                    "role": "system",
                    "content": (
                        "Extract governorate, intent_type, requested_units from "
                        "Tunisian Darja. Return JSON. Allowed governorates: "
                        "Kasserine, Sidi_Bouzid, Gafsa, Kairouan, Tozeur, Sfax, "
                        "Beja, Tunis. intent_type is URGENT_QUOTA_AND_ANOMALY_CHECK "
                        "or ROUTINE_STATUS_QUERY. Defaults: Kasserine, 1800 routine, "
                        "3200 urgent."
                    ),
                },
                {"role": "user", "content": transcript},
            ],
        },
        timeout=30,
    )
    response.raise_for_status()
    return json.loads(response.json()["message"]["content"])


def transcribe_darja_audio(audio_bytes: bytes, filename: str = "audio.wav") -> str:
    """Transcribe uploaded audio with Groq Whisper before intent extraction."""
    api_key = os.getenv("GROQ_API_KEY", "").strip()
    if not api_key or api_key.startswith("gsk_your_"):
        raise RuntimeError("A real GROQ_API_KEY is required for audio transcription")
    if not isinstance(audio_bytes, bytes) or not audio_bytes:
        raise ValueError("audio_bytes must contain a non-empty audio file")
    safe_filename = Path(filename).name or "audio.wav"
    response = requests.post(
        "https://api.groq.com/openai/v1/audio/transcriptions",
        headers={"Authorization": f"Bearer {api_key}"},
        files={"file": (safe_filename, audio_bytes, "application/octet-stream")},
        data={
            "model": os.getenv("GROQ_WHISPER_MODEL", "whisper-large-v3-turbo"),
            "language": "ar",
            "response_format": "json",
        },
        timeout=60,
    )
    response.raise_for_status()
    transcript = response.json().get("text", "").strip()
    if not transcript:
        raise ValueError("Groq Whisper returned an empty transcript")
    return transcript


def extract_darja_intent(transcript: str) -> dict[str, Any]:
    """Use the configured LLM, and fall back to the tested deterministic skill."""
    if not isinstance(transcript, str):
        raise TypeError("transcript must be a string")
    provider = os.getenv("AGENT_LLM_PROVIDER", "groq").casefold()
    if provider not in {"groq", "ollama", "rule_based"}:
        raise ValueError("AGENT_LLM_PROVIDER must be groq, ollama, or rule_based")
    try:
        if provider == "groq":
            intent = _validate_intent(_request_groq(transcript), transcript)
            intent["llm_provider"] = "groq"
            return intent
        if provider == "ollama":
            intent = _validate_intent(_request_ollama(transcript), transcript)
            intent["llm_provider"] = "ollama"
            return intent
    except (
        requests.RequestException,
        KeyError,
        TypeError,
        ValueError,
        RuntimeError,
        json.JSONDecodeError,
    ):
        pass

    intent = DarjaDialectParserSkill().execute(transcript)
    intent["llm_provider"] = "rule_based_fallback"
    return intent
