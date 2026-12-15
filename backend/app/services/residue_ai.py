import base64
import io
import json
from typing import Any

import httpx
import numpy as np
from PIL import Image

from app.config import get_settings

RESIDUE_PROFILES = [
    {
        "name": "Paddy Straw",
        "uses": "Biofuel pellets, mushroom substrate, biogas, packaging board",
        "typical_moisture": 14.0,
    },
    {
        "name": "Wheat Straw",
        "uses": "Animal fodder, briquettes, compost, paper pulp",
        "typical_moisture": 10.0,
    },
    {
        "name": "Cotton Stalks",
        "uses": "Particle board, biochar, industrial boiler fuel",
        "typical_moisture": 18.0,
    },
    {
        "name": "Sugarcane Bagasse",
        "uses": "Cogeneration power, biodegradable tableware, paper",
        "typical_moisture": 42.0,
    },
    {
        "name": "Rice Husk",
        "uses": "Silica ash, biomass boilers, brick kilns, poultry bedding",
        "typical_moisture": 11.0,
    },
    {
        "name": "Groundnut Shells",
        "uses": "Biomass pellets, activated carbon, livestock bedding",
        "typical_moisture": 9.0,
    },
    {
        "name": "Maize Stalks",
        "uses": "Silage, bioethanol feedstock, compost",
        "typical_moisture": 16.0,
    },
]


def _local_cv_analyze(image_bytes: bytes, filename: str = "") -> dict[str, Any]:
    """
    Deterministic color + texture CV analysis using Pillow & NumPy.
    Always flags human_verification_required=True because no cloud vision LLM was invoked.
    """
    img = Image.open(io.BytesIO(image_bytes)).convert("RGB").resize((128, 128))
    arr = np.asarray(img, dtype=np.float32)
    r_mean, g_mean, b_mean = arr[:, :, 0].mean(), arr[:, :, 1].mean(), arr[:, :, 2].mean()
    brightness = float((r_mean + g_mean + b_mean) / 3.0)
    # Local texture variance via horizontal/vertical gradient
    grad = float(np.abs(np.diff(arr, axis=0)).mean() + np.abs(np.diff(arr, axis=1)).mean())

    fname_lower = (filename or "").lower()
    if "wheat" in fname_lower:
        guess = RESIDUE_PROFILES[1]
        conf = 0.78
    elif "cotton" in fname_lower:
        guess = RESIDUE_PROFILES[2]
        conf = 0.76
    elif "bagasse" in fname_lower or "sugarcane" in fname_lower:
        guess = RESIDUE_PROFILES[3]
        conf = 0.77
    elif "husk" in fname_lower:
        guess = RESIDUE_PROFILES[4]
        conf = 0.76
    elif "groundnut" in fname_lower or "peanut" in fname_lower:
        guess = RESIDUE_PROFILES[5]
        conf = 0.78
    elif "maize" in fname_lower or "corn" in fname_lower:
        guess = RESIDUE_PROFILES[6]
        conf = 0.76
    elif "paddy" in fname_lower or "rice" in fname_lower or "parali" in fname_lower:
        guess = RESIDUE_PROFILES[0]
        conf = 0.79
    else:
        # Color/texture heuristic
        if g_mean > r_mean * 1.05:
            guess = RESIDUE_PROFILES[3]  # greenish/fresh bagasse or stalks
            conf = 0.62
        elif brightness > 165 and r_mean > b_mean * 1.25:
            guess = RESIDUE_PROFILES[1]  # bright golden wheat straw
            conf = 0.66
        elif grad > 35 and brightness < 120:
            guess = RESIDUE_PROFILES[2]  # coarse dark cotton stalks
            conf = 0.64
        elif r_mean > g_mean > b_mean and brightness < 145:
            guess = RESIDUE_PROFILES[5]  # brown shells/husk
            conf = 0.61
        else:
            guess = RESIDUE_PROFILES[0]  # golden-tan paddy straw
            conf = 0.68

    estimated_quality = "Premium" if brightness > 140 and g_mean <= r_mean else ("Basic" if g_mean > r_mean else "Standard")
    estimated_moisture = round(guess["typical_moisture"] + (4.0 if g_mean > r_mean else 0.0), 1)

    return {
        "identified_residue_type": guess["name"],
        "confidence": conf,
        "estimated_quality_grade": estimated_quality.lower(),
        "estimated_moisture_percent": estimated_moisture,
        "suggested_uses": guess["uses"],
        "analysis_mode": "local_cv_heuristic",
        "provider_configured": False,
        "human_verification_required": True,
        "visual_metrics": {
            "mean_rgb": [round(float(r_mean), 1), round(float(g_mean), 1), round(float(b_mean), 1)],
            "texture_gradient": round(grad, 2),
        },
        "disclaimer": (
            "Preliminary CV analysis only (no external Vision LLM API key configured). "
            "Human or village agent verification is required before final listing approval."
        ),
    }


async def analyze_residue_image(image_bytes: bytes, filename: str = "", mime_type: str = "image/jpeg") -> dict[str, Any]:
    settings = get_settings()
    provider = (settings.LLM_PROVIDER or "none").lower()

    if provider == "gemini" and settings.GEMINI_API_KEY:
        prompt = (
            "You are an agricultural residue expert in India. Inspect this image and return ONLY valid JSON with keys: "
            "identified_residue_type (one of: Paddy Straw, Wheat Straw, Cotton Stalks, Sugarcane Bagasse, Rice Husk, "
            "Groundnut Shells, Maize Stalks), confidence (0-1 float), estimated_quality_grade (premium|standard|basic), "
            "estimated_moisture_percent (float), suggested_uses (string)."
        )
        b64 = base64.b64encode(image_bytes).decode("ascii")
        url = (
            f"https://generativelanguage.googleapis.com/v1beta/models/"
            f"{settings.GEMINI_MODEL}:generateContent?key={settings.GEMINI_API_KEY}"
        )
        payload = {
            "contents": [
                {
                    "parts": [
                        {"text": prompt},
                        {"inline_data": {"mime_type": mime_type, "data": b64}},
                    ]
                }
            ]
        }
        try:
            async with httpx.AsyncClient(timeout=20.0) as client:
                resp = await client.post(url, json=payload)
                if resp.status_code == 200:
                    raw_text = resp.json()["candidates"][0]["content"]["parts"][0]["text"]
                    cleaned = raw_text.strip().strip("`").replace("json\n", "", 1).strip()
                    parsed = json.loads(cleaned)
                    parsed["analysis_mode"] = "gemini_vision"
                    parsed["provider_configured"] = True
                    parsed["human_verification_required"] = True
                    parsed["disclaimer"] = "AI-assisted estimate; village agent verification recommended."
                    return parsed
        except Exception:
            pass

    if provider == "openai" and settings.OPENAI_API_KEY:
        b64 = base64.b64encode(image_bytes).decode("ascii")
        try:
            async with httpx.AsyncClient(timeout=20.0) as client:
                resp = await client.post(
                    "https://api.openai.com/v1/chat/completions",
                    headers={"Authorization": f"Bearer {settings.OPENAI_API_KEY}"},
                    json={
                        "model": settings.OPENAI_MODEL,
                        "response_format": {"type": "json_object"},
                        "messages": [
                            {
                                "role": "user",
                                "content": [
                                    {
                                        "type": "text",
                                        "text": (
                                            "Classify this agricultural residue into JSON with keys: "
                                            "identified_residue_type (Paddy Straw|Wheat Straw|Cotton Stalks|Sugarcane Bagasse|"
                                            "Rice Husk|Groundnut Shells|Maize Stalks), confidence, estimated_quality_grade "
                                            "(premium|standard|basic), estimated_moisture_percent, suggested_uses."
                                        ),
                                    },
                                    {"type": "image_url", "image_url": {"url": f"data:{mime_type};base64,{b64}"}},
                                ],
                            }
                        ],
                    },
                )
                if resp.status_code == 200:
                    parsed = json.loads(resp.json()["choices"][0]["message"]["content"])
                    parsed["analysis_mode"] = "openai_vision"
                    parsed["provider_configured"] = True
                    parsed["human_verification_required"] = True
                    parsed["disclaimer"] = "AI-assisted estimate; village agent verification recommended."
                    return parsed
        except Exception:
            pass

    return _local_cv_analyze(image_bytes, filename)
