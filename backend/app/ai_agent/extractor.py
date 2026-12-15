import re
from typing import Any, Optional

# Extensible multilingual keyword mapping for Indian agricultural residues
RESIDUE_SYNONYMS: dict[str, list[str]] = {
    "Paddy Straw": [
        "paddy straw", "paddy", "rice straw", "parali", "dhaan", "dhan",
        "धान", "पराली", "धान की पराली", "भात पेंढा", "पेंढा",
    ],
    "Wheat Straw": [
        "wheat straw", "wheat", "bhusa", "gehu", "gehun",
        "गेहूं", "भूसा", "गव्हाचा पेंढा",
    ],
    "Cotton Stalks": [
        "cotton stalks", "cotton", "kapas", "kapus",
        "कपास", "कापूस", "कापसाच्या काड्या",
    ],
    "Sugarcane Bagasse": [
        "sugarcane bagasse", "bagasse", "sugarcane", "ganna", "khoi",
        "गन्ना", "खोई", "ऊस", "उसाची चिपाडे",
    ],
    "Rice Husk": [
        "rice husk", "husk", "chhilka", "bhusi", "धान की भूसी", "भुसी",
    ],
    "Groundnut Shells": [
        "groundnut shells", "groundnut", "peanut", "moongfali",
        "मूंगफली", "भुईमूग",
    ],
    "Maize Stalks": [
        "maize stalks", "maize", "corn", "makka",
        "मक्का", "मका",
    ],
}

UNIT_PATTERNS = [
    (r"\b(tonnes?|tons?|metric\s*tons?|mt|टन|टन)\b", "tonnes"),
    (r"\b(quintals?|qtl|क्विंटल)\b", "quintals"),
    (r"\b(kg|kilograms?|kilo|किलो)\b", "kg"),
]

ESCALATION_KEYWORDS = [
    "human", "agent", "representative", "operator", "complaint", "dispute",
    "इंसान", "एजेंट", "अधिकारी", "शिकायत", "मदद", "माणूस",
]

PRICE_QUERY_KEYWORDS = ["price", "rate", "bhav", "cost", "भाव", "रेट", "दर", "किंमत"]
STATUS_QUERY_KEYWORDS = ["status", "order", "pickup", "payment", "पैसा", "ऑर्डर", "स्थिति"]


def extract_residue_entities(text: str, existing: Optional[dict[str, Any]] = None) -> dict[str, Any]:
    """
    Extract structured agricultural residue details from Hindi, English, or Marathi text.
    Merges into `existing` state across multi-turn conversations.
    """
    info = dict(existing or {})
    cleaned = (text or "").strip()
    lower = cleaned.lower()

    # 1. Check escalation or special intents
    if any(kw in lower for kw in ESCALATION_KEYWORDS):
        info["intent"] = "human_escalation"
    elif any(kw in lower for kw in PRICE_QUERY_KEYWORDS) and not re.search(r"\d+", lower):
        info["intent"] = "price_inquiry"
    elif any(kw in lower for kw in STATUS_QUERY_KEYWORDS) and not re.search(r"\d+", lower):
        info["intent"] = "status_inquiry"

    # 2. Match residue type
    for canonical, keywords in RESIDUE_SYNONYMS.items():
        if any(kw in lower for kw in keywords):
            info["residue_type"] = canonical
            info.setdefault("intent", "list_residue")
            break

    # 3. Extract quantity and unit
    qty_match = re.search(
        r"(\d+(?:\.\d+)?)\s*(tonnes?|tons?|mt|kg|kilograms?|kilo|quintals?|qtl|टन|किलो|क्विंटल)?",
        lower,
    )
    if qty_match:
        val = float(qty_match.group(1))
        unit_word = (qty_match.group(2) or "").strip()
        unit = "tonnes"
        for pattern, mapped_unit in UNIT_PATTERNS:
            if re.search(pattern, unit_word or lower):
                unit = mapped_unit
                break
        if unit == "quintals":
            info["quantity"] = round(val * 0.1, 4)
            info["unit"] = "tonnes"
            info["raw_quantity"] = f"{val} quintals"
        elif unit == "kg":
            info["quantity"] = round(val / 1000.0, 4)
            info["unit"] = "tonnes"
            info["raw_quantity"] = f"{val} kg"
        else:
            info["quantity"] = round(val, 4)
            info["unit"] = "tonnes"
            info["raw_quantity"] = f"{val} tonnes"
        info.setdefault("intent", "list_residue")

    # 4. Extract village / location hint
    loc_match = re.search(
        r"(?:from|in|at|village|gaon|गाँव|गांव|मध्ये)\s+([a-zA-Z\u0900-\u097F][a-zA-Z\u0900-\u097F\s]{1,35})",
        cleaned,
        flags=re.IGNORECASE,
    )
    if loc_match:
        loc_val = loc_match.group(1).strip(" .,!?")
        # Trim trailing filler words
        loc_val = re.sub(r"\b(me|hai|mein|village|gaon)\b", "", loc_val, flags=re.IGNORECASE).strip()
        if loc_val:
            info["location"] = loc_val

    # 5. Availability / readiness
    if any(w in lower for w in ["ready", "available", "immediate", "today", "तैयार", "उपलब्ध", "अभी"]):
        info["availability"] = "immediate"
    elif any(w in lower for w in ["next week", "days", "later", "अगले", "बाद"]):
        info["availability"] = "upcoming"
    else:
        info.setdefault("availability", "available")

    return info


def missing_listing_fields(extracted: dict[str, Any]) -> list[str]:
    missing = []
    if not extracted.get("residue_type"):
        missing.append("residue_type")
    if not extracted.get("quantity") or float(extracted.get("quantity", 0)) <= 0:
        missing.append("quantity")
    return missing
