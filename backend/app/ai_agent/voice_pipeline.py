import json
from typing import Any, Optional

import httpx

from app.ai_agent.engine import process_conversation_turn
from app.config import get_settings


def pipeline_capabilities() -> dict[str, Any]:
    settings = get_settings()
    return {
        "supported_languages": ["hi", "en", "mr"],
        "extensible_languages": ["pa", "gu", "ta", "te", "kn", "bn"],
        "stt": {
            "provider": settings.STT_PROVIDER,
            "configured": (
                (settings.STT_PROVIDER == "deepgram" and bool(settings.DEEPGRAM_API_KEY))
                or (settings.STT_PROVIDER == "openai_whisper" and bool(settings.OPENAI_API_KEY))
            ),
        },
        "llm": {
            "provider": settings.LLM_PROVIDER,
            "configured": (
                (settings.LLM_PROVIDER == "gemini" and bool(settings.GEMINI_API_KEY))
                or (settings.LLM_PROVIDER == "openai" and bool(settings.OPENAI_API_KEY))
            ),
        },
        "tts": {
            "provider": settings.TTS_PROVIDER,
            "configured": (
                (settings.TTS_PROVIDER == "elevenlabs" and bool(settings.ELEVENLABS_API_KEY))
                or (settings.TTS_PROVIDER == "openai" and bool(settings.OPENAI_API_KEY))
            ),
        },
        "nlu_fallback": "Built-in multilingual Hindi/English/Marathi agricultural entity extractor active.",
    }


async def run_nlu_and_reply(
    *,
    utterance: str,
    language: str,
    extracted_so_far: Optional[dict[str, Any]] = None,
    rates_summary: str = "",
    status_summary: str = "",
) -> dict[str, Any]:
    """
    If an external LLM (Gemini / OpenAI) is configured, enrich entity extraction with it;
    otherwise run the deterministic multilingual engine directly.
    """
    settings = get_settings()
    provider = (settings.LLM_PROVIDER or "none").lower()

    if provider == "gemini" and settings.GEMINI_API_KEY:
        prompt = (
            f"Extract agricultural residue info from farmer speech ({language}): '{utterance}'. "
            f"Previous extracted JSON: {json.dumps(extracted_so_far or {})}. "
            "Return ONLY JSON with optional keys: residue_type (one of Paddy Straw, Wheat Straw, Cotton Stalks, "
            "Sugarcane Bagasse, Rice Husk, Groundnut Shells, Maize Stalks), quantity (float in tonnes), "
            "location (string), intent (list_residue|price_inquiry|status_inquiry|human_escalation)."
        )
        url = (
            f"https://generativelanguage.googleapis.com/v1beta/models/"
            f"{settings.GEMINI_MODEL}:generateContent?key={settings.GEMINI_API_KEY}"
        )
        try:
            async with httpx.AsyncClient(timeout=12.0) as client:
                resp = await client.post(url, json={"contents": [{"parts": [{"text": prompt}]}]})
                if resp.status_code == 200:
                    raw = resp.json()["candidates"][0]["content"]["parts"][0]["text"]
                    cleaned = raw.strip().strip("`").replace("json\n", "", 1).strip()
                    llm_json = json.loads(cleaned)
                    merged = dict(extracted_so_far or {})
                    merged.update({k: v for k, v in llm_json.items() if v is not None})
                    return process_conversation_turn(
                        utterance=utterance,
                        language=language,
                        extracted_so_far=merged,
                        rates_summary=rates_summary,
                        status_summary=status_summary,
                    )
        except Exception:
            pass

    return process_conversation_turn(
        utterance=utterance,
        language=language,
        extracted_so_far=extracted_so_far,
        rates_summary=rates_summary,
        status_summary=status_summary,
    )
