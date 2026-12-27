from copy import deepcopy

from backend.app.agents.intent_classifier import classify_intent
from backend.app.agents.language_detector import detect_language
from backend.app.services.reattempt_validator import validate_reattempt


MESSAGES = {
    "unknown": {
        "english": "I can help with delivery rescheduling, address correction or online payment. What would you like to do?",
        "hindi": "मैं डिलीवरी की तारीख बदलने, पता ठीक करने या ऑनलाइन भुगतान में मदद कर सकता हूँ। आप क्या करना चाहेंगे?",
        "hinglish": "Main delivery reschedule, address correction ya online payment mein help kar sakta hoon. Aap kya karna chahenge?",
        "tamil": "டெலிவரி தேதியை மாற்ற, முகவரியைத் திருத்த அல்லது ஆன்லைனில் பணம் செலுத்த உதவ முடியும். உங்களுக்கு என்ன உதவி வேண்டும்?",
    },
    "empty": {
        "english": "Sorry, I couldn't understand that. Could you please try again?",
        "hindi": "माफ़ कीजिए, मैं आपका संदेश समझ नहीं पाया। कृपया दोबारा बताएं।",
        "hinglish": "Sorry, main aapka message samajh nahi paya. Please dobara batayein.",
        "tamil": "மன்னிக்கவும், உங்கள் செய்தியைப் புரிந்துகொள்ள முடியவில்லை. மீண்டும் அனுப்ப முடியுமா?",
    },
    "opt_out": {
        "english": "You will no longer receive delivery messages from us.",
        "hindi": "आपको हमारी ओर से आगे कोई डिलीवरी संदेश नहीं भेजा जाएगा।",
        "hinglish": "Aapko hamari taraf se ab delivery messages nahi bheje jayenge.",
        "tamil": "இனிமேல் எங்களிடமிருந்து டெலிவரி செய்திகள் வராது.",
    },
    "already_opted_out": {
        "english": "You have been opted out. No further messages will be sent.",
        "hindi": "आपने संदेश बंद करने का अनुरोध किया है। आगे कोई संदेश नहीं भेजा जाएगा।",
        "hinglish": "Aapne messages band karne ko kaha hai. Ab koi message nahi bheja jayega.",
        "tamil": "நீங்கள் செய்திகளை நிறுத்தக் கோரியுள்ளீர்கள். இனி செய்திகள் அனுப்பப்படாது.",
    },
    "closed": {
        "english": "This conversation is closed. Please contact our support team if you need further assistance.",
        "hindi": "यह बातचीत समाप्त हो गई है। अधिक सहायता के लिए हमारी सपोर्ट टीम से संपर्क करें।",
        "hinglish": "Yeh conversation close ho gayi hai. Aur help ke liye support team se contact karein.",
        "tamil": "இந்த உரையாடல் முடிக்கப்பட்டது. கூடுதல் உதவிக்கு எங்கள் ஆதரவுக் குழுவைத் தொடர்பு கொள்ளுங்கள்.",
    },
    "human_takeover": {
        "english": "A support team member will assist you shortly.",
        "hindi": "हमारी सपोर्ट टीम का एक सदस्य जल्द ही आपकी मदद करेगा।",
        "hinglish": "Hamari support team ka member jald hi aapki help karega.",
        "tamil": "எங்கள் ஆதரவுக் குழு உறுப்பினர் விரைவில் உங்களுக்கு உதவுவார்.",
    },
    "reschedule_start": {
        "english": "We can help arrange another delivery attempt. Which date would you prefer? Please use YYYY-MM-DD.",
        "hindi": "हम दोबारा डिलीवरी की व्यवस्था कर सकते हैं। आप कौन सी तारीख चाहेंगे? कृपया YYYY-MM-DD प्रारूप में बताएं।",
        "hinglish": "Hum dobara delivery arrange kar sakte hain. Aap kaunsi date chahenge? YYYY-MM-DD format mein batayein.",
        "tamil": "மீண்டும் டெலிவரி ஏற்பாடு செய்யலாம். எந்த தேதியை விரும்புகிறீர்கள்? YYYY-MM-DD வடிவில் தெரிவிக்கவும்.",
    },
    "ask_slot": {
        "english": "Which delivery slot would you prefer: morning, afternoon or evening?",
        "hindi": "आप कौन सा डिलीवरी समय चाहेंगे: सुबह, दोपहर या शाम?",
        "hinglish": "Aap kaunsa delivery slot chahenge: morning, afternoon ya evening?",
        "tamil": "எந்த டெலிவரி நேரத்தை விரும்புகிறீர்கள்: காலை, மதியம் அல்லது மாலை?",
    },
    "invalid_slot": {
        "english": "Please choose morning, afternoon or evening.",
        "hindi": "कृपया सुबह, दोपहर या शाम में से एक समय चुनें।",
        "hinglish": "Please morning, afternoon ya evening mein se ek slot choose karein.",
        "tamil": "காலை, மதியம் அல்லது மாலை ஆகியவற்றில் ஒன்றைத் தேர்ந்தெடுக்கவும்.",
    },
    "confirm_reattempt": {
        "english": "Please confirm your delivery reattempt for {date} in the {slot} slot. Reply YES to confirm.",
        "hindi": "कृपया {date} को {slot} समय पर दोबारा डिलीवरी की पुष्टि करें। पुष्टि के लिए YES लिखें।",
        "hinglish": "{date} ko {slot} slot mein delivery confirm karein. Confirm karne ke liye YES reply karein.",
        "tamil": "{date} அன்று {slot} நேரத்தில் மீண்டும் டெலிவரி செய்ய உறுதிப்படுத்தவும். YES என்று பதிலளிக்கவும்.",
    },
    "confirm_yes_no": {
        "english": "Please reply YES to confirm or NO to choose another delivery date.",
        "hindi": "पुष्टि करने के लिए YES या दूसरी तारीख चुनने के लिए NO लिखें।",
        "hinglish": "Confirm karne ke liye YES ya doosri date choose karne ke liye NO reply karein.",
        "tamil": "உறுதிப்படுத்த YES அல்லது வேறு தேதியைத் தேர்ந்தெடுக்க NO என்று பதிலளிக்கவும்.",
    },
    "reattempt_ready": {
        "english": "Thank you. Your delivery request is ready for confirmation.",
        "hindi": "धन्यवाद। आपका डिलीवरी अनुरोध पुष्टि के लिए तैयार है।",
        "hinglish": "Thank you. Aapka delivery request confirmation ke liye ready hai.",
        "tamil": "நன்றி. உங்கள் டெலிவரி கோரிக்கை உறுதிப்படுத்தத் தயாராக உள்ளது.",
    },
    "ask_new_date": {
        "english": "No problem. Which date would you prefer? Please use YYYY-MM-DD.",
        "hindi": "कोई बात नहीं। आप कौन सी तारीख चाहेंगे? कृपया YYYY-MM-DD प्रारूप में बताएं।",
        "hinglish": "Koi baat nahi. Aap kaunsi date chahenge? YYYY-MM-DD format mein batayein.",
        "tamil": "பரவாயில்லை. எந்த தேதியை விரும்புகிறீர்கள்? YYYY-MM-DD வடிவில் தெரிவிக்கவும்.",
    },
    "address_start": {
        "english": "We can help correct your delivery address. Please share your house number and street address.",
        "hindi": "हम आपका डिलीवरी पता ठीक करने में मदद कर सकते हैं। कृपया मकान नंबर और सड़क का पता बताएं।",
        "hinglish": "Hum aapka delivery address correct kar sakte hain. Please house number aur street address batayein.",
        "tamil": "உங்கள் டெலிவரி முகவரியைத் திருத்த உதவ முடியும். வீட்டு எண் மற்றும் தெரு முகவரியைத் தெரிவிக்கவும்.",
    },
    "ask_landmark": {
        "english": "Please share a nearby landmark.",
        "hindi": "कृपया पास का कोई लैंडमार्क बताएं।",
        "hinglish": "Please paas ka koi landmark batayein.",
        "tamil": "அருகிலுள்ள அடையாள இடத்தைத் தெரிவிக்கவும்.",
    },
    "ask_city": {
        "english": "Please share your city.",
        "hindi": "कृपया अपने शहर का नाम बताएं।",
        "hinglish": "Please apne city ka naam batayein.",
        "tamil": "உங்கள் நகரத்தின் பெயரைத் தெரிவிக்கவும்.",
    },
    "ask_pincode": {
        "english": "Please enter your 6-digit delivery pincode.",
        "hindi": "कृपया अपना 6 अंकों का डिलीवरी पिनकोड बताएं।",
        "hinglish": "Please apna 6-digit delivery pincode batayein.",
        "tamil": "உங்கள் 6 இலக்க டெலிவரி அஞ்சல் குறியீட்டை உள்ளிடவும்.",
    },
    "invalid_pincode": {
        "english": "Please enter a valid 6-digit pincode.",
        "hindi": "कृपया सही 6 अंकों का पिनकोड दर्ज करें।",
        "hinglish": "Please sahi 6-digit pincode enter karein.",
        "tamil": "சரியான 6 இலக்க அஞ்சல் குறியீட்டை உள்ளிடவும்.",
    },
    "address_ready": {
        "english": "Thank you. Your address details have been collected and will be checked for serviceability.",
        "hindi": "धन्यवाद। आपका पता मिल गया है। अब इसकी डिलीवरी सेवा उपलब्धता जांची जाएगी।",
        "hinglish": "Thank you. Aapka address mil gaya hai. Ab serviceability check ki jayegi.",
        "tamil": "நன்றி. உங்கள் முகவரி பெறப்பட்டது. டெலிவரி சேவை கிடைக்கிறதா எனச் சரிபார்க்கப்படும்.",
    },
    "prepaid_start": {
        "english": "Would you like to change this order from Cash on Delivery to prepaid payment? Reply YES or NO.",
        "hindi": "क्या आप इस ऑर्डर को कैश ऑन डिलीवरी से ऑनलाइन भुगतान में बदलना चाहेंगे? YES या NO लिखें।",
        "hinglish": "Kya aap COD se online prepaid payment mein switch karna chahenge? YES ya NO reply karein.",
        "tamil": "இந்த ஆர்டரை பணம் செலுத்தி பெறும் முறையிலிருந்து முன்பணம் செலுத்தும் முறைக்கு மாற்ற விரும்புகிறீர்களா? YES அல்லது NO என்று பதிலளிக்கவும்.",
    },
    "prepaid_ready": {
        "english": "Thank you. Your prepaid payment request is ready. We will use the official payment link provided by the delivery system.",
        "hindi": "धन्यवाद। आपका प्रीपेड भुगतान अनुरोध तैयार है। भुगतान के लिए आधिकारिक लिंक का उपयोग किया जाएगा।",
        "hinglish": "Thank you. Aapka prepaid request ready hai. Official payment link hi use kiya jayega.",
        "tamil": "நன்றி. உங்கள் முன்பணம் செலுத்தும் கோரிக்கை தயாராக உள்ளது. அதிகாரப்பூர்வ கட்டண இணைப்பு பயன்படுத்தப்படும்.",
    },
    "prepaid_no": {
        "english": "No problem. Your payment preference has not been changed.",
        "hindi": "कोई बात नहीं। आपके भुगतान का तरीका नहीं बदला गया है।",
        "hinglish": "Koi baat nahi. Aapka payment mode change nahi kiya gaya hai.",
        "tamil": "பரவாயில்லை. உங்கள் கட்டண முறை மாற்றப்படவில்லை.",
    },
    "ask_family": {
        "english": "Sometimes a family member places an order. Did anyone in your family place this order? Please reply YES or NO.",
        "hindi": "कभी-कभी परिवार का कोई सदस्य ऑर्डर करता है। क्या आपके परिवार में किसी ने यह ऑर्डर किया था? YES या NO लिखें।",
        "hinglish": "Kabhi family member order karte hain. Kya aapke family mein kisi ne yeh order kiya tha? YES ya NO reply karein.",
        "tamil": "சில நேரங்களில் குடும்ப உறுப்பினர் ஆர்டர் செய்திருக்கலாம். உங்கள் குடும்பத்தில் யாராவது இந்த ஆர்டரைச் செய்தார்களா? YES அல்லது NO என்று பதிலளிக்கவும்.",
    },
    "ask_delivery_choice": {
        "english": "Thanks for clarifying. Would you like us to arrange delivery?",
        "hindi": "स्पष्ट करने के लिए धन्यवाद। क्या आप डिलीवरी करवाना चाहेंगे?",
        "hinglish": "Clarify karne ke liye thank you. Kya aap delivery arrange karwana chahenge?",
        "tamil": "விளக்கியதற்கு நன்றி. டெலிவரி ஏற்பாடு செய்ய வேண்டுமா?",
    },
    "ask_rto": {
        "english": "Understood. Please confirm: should we return this shipment to the sender? Reply YES or NO.",
        "hindi": "समझ गया। कृपया पुष्टि करें: क्या इस पार्सल को भेजने वाले के पास वापस भेजना चाहिए? YES या NO लिखें।",
        "hinglish": "Samajh gaya. Kya shipment sender ko return kar dein? YES ya NO reply karein.",
        "tamil": "புரிந்தது. இந்தப் பார்சலை அனுப்புநரிடம் திருப்பி அனுப்ப வேண்டுமா? YES அல்லது NO என்று பதிலளிக்கவும்.",
    },
    "rto_ready": {
        "english": "Thank you. Your return request is ready for processing.",
        "hindi": "धन्यवाद। आपका रिटर्न अनुरोध प्रक्रिया के लिए तैयार है।",
        "hinglish": "Thank you. Aapka return request process ke liye ready hai.",
        "tamil": "நன்றி. உங்கள் திருப்பி அனுப்பும் கோரிக்கை செயலாக்கத்திற்குத் தயாராக உள்ளது.",
    },
    "no_delivery": {
        "english": "Understood. We will not arrange another delivery attempt.",
        "hindi": "समझ गया। हम दोबारा डिलीवरी की व्यवस्था नहीं करेंगे।",
        "hinglish": "Samajh gaya. Hum dobara delivery arrange nahi karenge.",
        "tamil": "புரிந்தது. மீண்டும் டெலிவரி ஏற்பாடு செய்யமாட்டோம்.",
    },
    "no_rto": {
        "english": "Understood. We will not submit a return request.",
        "hindi": "समझ गया। हम रिटर्न अनुरोध नहीं भेजेंगे।",
        "hinglish": "Samajh gaya. Hum return request submit nahi karenge.",
        "tamil": "புரிந்தது. திருப்பி அனுப்பும் கோரிக்கையைச் சமர்ப்பிக்கமாட்டோம்.",
    },
}


def new_conversation() -> dict:
    return {
        "status": "active",
        "intent": None,
        "step": None,
        "language": "english",
        "data": {},
    }


def get_message(key: str, language: str, **kwargs) -> str:
    """Return a translated response, falling back to English."""

    translations = MESSAGES.get(key, {})
    template = translations.get(language) or translations.get("english", "")

    return template.format(**kwargs)


def response(
    state: dict,
    message: str,
    action: str = "continue",
) -> dict:
    return {
        "state": state,
        "reply": message,
        "action": action,
    }


def process_message(
    state: dict,
    message: str,
    detected_intent: dict | None = None,
) -> dict:
    state = deepcopy(state)

    # Do not process additional messages after opt-out.
    if state.get("status") == "opted_out":
        language = state.get("language", "english")
        return response(
            state,
            get_message("already_opted_out", language),
            "ignore",
        )

    if not isinstance(message, str) or not message.strip():
        language = state.get("language", "english")
        return response(
            state,
            get_message("empty", language),
        )

    # Detect and remember the customer's language.
    language_result = detect_language(message)

    if language_result["language"] != "unknown":
        state["language"] = language_result["language"]

    language = state.get("language", "english")

    # STOP is always classified locally before any AI intent override.
    detected = classify_intent(message)

    if detected["intent"] == "opt_out":
        state["status"] = "opted_out"
        state["intent"] = "opt_out"
        state["step"] = None
        state["data"] = {}

        return response(
            state,
            get_message("opt_out", language),
            "opt_out",
        )

    # Accept supported Gemini intents only after STOP handling.
    allowed_intents = {
        "reschedule",
        "address_update",
        "switch_prepaid",
        "not_ordered",
        "refusal",
        "human_help",
        "abusive",
        "unknown",
    }

    if (
        isinstance(detected_intent, dict)
        and detected_intent.get("intent") in allowed_intents
    ):
        detected = detected_intent

    if state.get("status") == "closed":
        return response(
            state,
            get_message("closed", language),
            "closed",
        )

    if state.get("status") == "human_takeover":
        return response(
            state,
            get_message("human_takeover", language),
            "human_takeover",
        )

    step = state.get("step")
    answer = message.strip().lower()

    yes_answers = {
        "yes", "yes please", "हाँ", "हां", "ஆம்",
        "haan", "han", "ji haan",
    }
    no_answers = {
        "no", "no thanks", "नहीं", "இல்லை",
        "nahi", "na",
    }

    # Continue the existing conversation.
    if step == "awaiting_date":
        date_validation = validate_reattempt(
            message.strip(),
            "morning",
        )

        if not date_validation["valid"]:
            state["step"] = "awaiting_date"
            state["data"].pop("date", None)
            state["data"].pop("slot", None)

            return response(
                state,
                get_message("ask_new_date", language)
                + " "
                + date_validation["message"],
            )

        state["data"]["date"] = date_validation["date"]
        state["step"] = "awaiting_slot"

        return response(
            state,
            get_message("ask_slot", language),
        )

    if step == "awaiting_slot":
        validation = validate_reattempt(
            state["data"].get("date", ""),
            message.strip(),
        )

        if not validation["valid"]:
            return response(
                state,
                get_message("invalid_slot", language)
                + " "
                + validation["message"],
            )

        state["data"]["date"] = validation["date"]
        state["data"]["slot"] = validation["slot"]
        state["step"] = "awaiting_reattempt_confirmation"

        return response(
            state,
            get_message(
                "confirm_reattempt",
                language,
                date=validation["date"],
                slot=validation["slot"],
            ),
        )

    if step == "awaiting_reattempt_confirmation":
        if answer in yes_answers:
            state["status"] = "pending_tms_write"
            state["step"] = None

            return response(
                state,
                get_message("reattempt_ready", language),
                "reattempt_requested",
            )

        if answer in no_answers:
            state["step"] = "awaiting_date"
            state["data"].pop("date", None)
            state["data"].pop("slot", None)

            return response(
                state,
                get_message("ask_new_date", language),
            )

        return response(
            state,
            get_message("confirm_yes_no", language),
        )

    if step == "awaiting_address_line":
        state["data"]["line1"] = message.strip()
        state["step"] = "awaiting_landmark"

        return response(
            state,
            get_message("ask_landmark", language),
        )

    if step == "awaiting_landmark":
        state["data"]["landmark"] = message.strip()
        state["step"] = "awaiting_city"

        return response(
            state,
            get_message("ask_city", language),
        )

    if step == "awaiting_city":
        state["data"]["city"] = message.strip()
        state["step"] = "awaiting_pincode"

        return response(
            state,
            get_message("ask_pincode", language),
        )

    if step == "awaiting_pincode":
        pincode = message.strip()

        if not pincode.isdigit() or len(pincode) != 6:
            return response(
                state,
                get_message("invalid_pincode", language),
            )

        state["data"]["pincode"] = pincode
        state["step"] = "address_ready_for_validation"

        return response(
            state,
            get_message("address_ready", language),
            "address_validation_required",
        )

    # Allow the customer to submit a replacement pincode
    # after the previous pincode failed TMS serviceability validation.
    if step == "awaiting_address_correction":
        pincode = message.strip()

        if not pincode.isdigit() or len(pincode) != 6:
            return response(
                state,
                get_message("invalid_pincode", language),
            )

        state["data"]["pincode"] = pincode
        state["step"] = "address_ready_for_validation"

        return response(
            state,
            get_message("address_ready", language),
            "address_validation_required",
        )

    if step == "awaiting_prepaid_confirmation":
        if answer in yes_answers:
            state["status"] = "pending_tms_write"
            state["step"] = None

            return response(
                state,
                get_message("prepaid_ready", language),
                "prepaid_requested",
            )

        if answer in no_answers:
            state["status"] = "closed"
            state["step"] = None

            return response(
                state,
                get_message("prepaid_no", language),
                "closed",
            )

        return response(
            state,
            get_message("confirm_yes_no", language),
        )

    if step == "awaiting_family_confirmation":
        if answer in yes_answers:
            state["step"] = "awaiting_delivery_choice"

            return response(
                state,
                get_message("ask_delivery_choice", language),
            )

        if answer in no_answers:
            state["step"] = "awaiting_rto_confirmation"

            return response(
                state,
                get_message("ask_rto", language),
            )

        return response(
            state,
            get_message("ask_family", language),
        )

    if step == "awaiting_delivery_choice":
        if answer in yes_answers:
            state["intent"] = "reschedule"
            state["step"] = "awaiting_date"

            return response(
                state,
                get_message("reschedule_start", language),
            )

        if answer in no_answers:
            state["status"] = "closed"
            state["step"] = None

            return response(
                state,
                get_message("no_delivery", language),
                "closed",
            )

        return response(
            state,
            get_message("ask_delivery_choice", language),
        )

    if step == "awaiting_rto_confirmation":
        if answer in yes_answers:
            state["status"] = "pending_tms_write"
            state["step"] = None

            return response(
                state,
                get_message("rto_ready", language),
                "rto_requested",
            )

        if answer in no_answers:
            state["status"] = "closed"
            state["step"] = None

            return response(
                state,
                get_message("no_rto", language),
                "closed",
            )

        return response(
            state,
            get_message("ask_rto", language),
        )

    # Handle new customer intents.
    intent = detected["intent"]
    state["intent"] = intent

    if intent == "reschedule":
        state["step"] = "awaiting_date"

        return response(
            state,
            get_message("reschedule_start", language),
        )

    if intent == "address_update":
        state["step"] = "awaiting_address_line"

        return response(
            state,
            get_message("address_start", language),
        )

    if intent == "switch_prepaid":
        state["step"] = "awaiting_prepaid_confirmation"

        return response(
            state,
            get_message("prepaid_start", language),
        )

    if intent == "not_ordered":
        state["step"] = "awaiting_family_confirmation"

        return response(
            state,
            get_message("ask_family", language),
        )

    if intent == "refusal":
        state["step"] = "awaiting_rto_confirmation"

        return response(
            state,
            get_message("ask_rto", language),
        )

    if intent in {"human_help", "abusive"}:
        state["status"] = "human_takeover"
        state["step"] = None

        return response(
            state,
            get_message("human_takeover", language),
            "human_takeover",
        )

    return response(
        state,
        get_message("unknown", language),
    )