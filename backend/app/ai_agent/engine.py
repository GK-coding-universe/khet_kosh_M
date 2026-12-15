from typing import Any, Optional

from app.ai_agent.extractor import extract_residue_entities, missing_listing_fields

# Extensible language packs: currently Hindi ('hi'), English ('en'), Marathi ('mr').
# Additional Indian regional languages (pa, gu, ta, te, kn) can be added here cleanly.
LANGUAGE_PACKS: dict[str, dict[str, str]] = {
    "en": {
        "greeting": (
            "Namaste{name}! This is KhetKosh AI Calling Assistant. With your consent, this call helps record your "
            "agricultural residue availability. What crop residue do you have available, and how many tonnes?"
        ),
        "ask_residue": "I didn't catch the crop residue type. Do you have paddy straw, wheat straw, cotton stalks, or sugarcane bagasse?",
        "ask_quantity": "Got it, {residue_type}. Roughly how many tonnes or quintals do you have ready for pickup?",
        "ask_location": "Which village or pickup point should our collection vehicle visit?",
        "draft_created": (
            "Thank you! I have created a draft listing for {quantity} tonnes of {residue_type} ({listing_code}). "
            "It is marked pending verification, and your village agent will confirm it shortly."
        ),
        "escalated": "Understood. I am transferring your request to a human KhetKosh village agent who will call you shortly.",
        "price_info": "Today's indicative rates on KhetKosh: {rates}. Final payout depends on quality and distance.",
        "status_info": "Your latest status on KhetKosh: {status_summary}",
        "unclear": "Sorry, I couldn't hear that clearly. Please tell me your crop residue type and quantity, or say 'agent' for human help.",
    },
    "hi": {
        "greeting": (
            "नमस्ते{name}! मैं खेतकोष AI सहायक बोल रहा हूँ। आपकी सहमति से यह कॉल आपके फसल अवशेष की जानकारी दर्ज करने के लिए है। "
            "आपके पास कौन-सा अवशेष उपलब्ध है और लगभग कितनी मात्रा (टन में) है?"
        ),
        "ask_residue": "क्षमा करें, अवशेष का प्रकार स्पष्ट नहीं हुआ। क्या आपके पास धान की पराली, गेहूं का भूसा, कपास या गन्ने की खोई है?",
        "ask_quantity": "ठीक है, {residue_type}। आपके पास लगभग कितने टन या क्विंटल अवशेष उपलब्ध है?",
        "ask_location": "पिकअप के लिए आपका गाँव या संग्रह स्थान कौन-सा है?",
        "draft_created": (
            "धन्यवाद! मैंने {quantity} टन {residue_type} की ड्राफ्ट लिस्टिंग ({listing_code}) बना दी है। "
            "यह सत्यापन के लिए लंबित है और ग्राम एजेंट जल्द पुष्टि करेंगे।"
        ),
        "escalated": "जी बिल्कुल। मैं आपका मामला हमारे मानव ग्राम एजेंट को भेज रहा हूँ, वे जल्द संपर्क करेंगे।",
        "price_info": "खेतकोष पर आज के अनुमानित भाव: {rates}। अंतिम भुगतान गुणवत्ता और दूरी पर निर्भर करता है।",
        "status_info": "खेतकोष पर आपकी ताज़ा स्थिति: {status_summary}",
        "unclear": "क्षमा करें, आपकी बात स्पष्ट नहीं समझ आई। कृपया अवशेष का नाम और मात्रा बताएं, या एजेंट से बात करने के लिए 'एजेंट' कहें।",
    },
    "mr": {
        "greeting": (
            "नमस्कार{name}! मी खेतकोष AI सहाय्यक बोलत आहे. तुमच्या संमतीने हा कॉल शेतीतील अवशेषांची नोंद करण्यासाठी आहे. "
            "तुमच्याकडे कोणते पीक अवशेष आणि किती टन उपलब्ध आहेत?"
        ),
        "ask_residue": "माफ करा, अवशेषाचा प्रकार समजला नाही. भात पेंढा, गव्हाचा पेंढा, कापूस काड्या किंवा उसाची चिपाडे आहेत का?",
        "ask_quantity": "ठीक आहे, {residue_type}. अंदाजे किती टन किंवा क्विंटल उपलब्ध आहे?",
        "ask_location": "पिकअपसाठी तुमचे गाव किंवा ठिकाण कोणते आहे?",
        "draft_created": (
            "धन्यवाद! {quantity} टन {residue_type} साठी ड्राफ्ट नोंदणी ({listing_code}) तयार केली आहे. "
            "गाव एजंट लवकरच पडताळणी करतील."
        ),
        "escalated": "ठीक आहे, मी तुमची विनंती मानवी गाव एजंटकडे पाठवत आहे.",
        "price_info": "खेतकोषवरील आजचे अंदाजे दर: {rates}.",
        "status_info": "तुमची सद्यस्थिती: {status_summary}",
        "unclear": "कृपया अवशेषाचा प्रकार आणि प्रमाण सांगा किंवा एजंटसाठी 'एजंट' म्हणा.",
    },
}


def get_lang_pack(language: str) -> dict[str, str]:
    lang = (language or "hi").lower()[:2]
    return LANGUAGE_PACKS.get(lang, LANGUAGE_PACKS["en"])


def build_greeting(language: str, farmer_name: Optional[str] = None) -> str:
    pack = get_lang_pack(language)
    name_part = f" {farmer_name}" if farmer_name else ""
    return pack["greeting"].format(name=name_part)


def process_conversation_turn(
    *,
    utterance: str,
    language: str,
    extracted_so_far: Optional[dict[str, Any]] = None,
    rates_summary: str = "Paddy Straw Rs 1,800/t, Wheat Straw Rs 2,600/t",
    status_summary: str = "No active orders yet.",
) -> dict[str, Any]:
    pack = get_lang_pack(language)
    updated = extract_residue_entities(utterance, existing=extracted_so_far)
    intent = updated.get("intent", "unknown")

    if intent == "human_escalation":
        return {
            "reply_text": pack["escalated"],
            "intent": "human_escalation",
            "extracted": updated,
            "ready_for_draft": False,
            "escalate": True,
        }

    if intent == "price_inquiry":
        return {
            "reply_text": pack["price_info"].format(rates=rates_summary),
            "intent": "price_inquiry",
            "extracted": updated,
            "ready_for_draft": False,
            "escalate": False,
        }

    if intent == "status_inquiry":
        return {
            "reply_text": pack["status_info"].format(status_summary=status_summary),
            "intent": "status_inquiry",
            "extracted": updated,
            "ready_for_draft": False,
            "escalate": False,
        }

    missing = missing_listing_fields(updated)
    if not missing:
        return {
            "reply_text": None,  # Caller formats draft_created once DB listing code exists
            "intent": "listing_complete",
            "extracted": updated,
            "ready_for_draft": True,
            "escalate": False,
        }

    if "residue_type" in missing and "quantity" in missing:
        reply = pack["unclear"]
    elif "residue_type" in missing:
        reply = pack["ask_residue"]
    else:
        reply = pack["ask_quantity"].format(residue_type=updated["residue_type"])

    return {
        "reply_text": reply,
        "intent": "collect_details",
        "extracted": updated,
        "ready_for_draft": False,
        "escalate": False,
    }
