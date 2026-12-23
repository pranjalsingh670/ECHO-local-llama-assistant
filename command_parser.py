"""
command_parser.py - Intent-Based Natural Language Parser for ECHO.

Redesigned for flexible, conversational intent detection (similar to Copilot, Alexa, Siri).
Differentiates CONTROL intents from INFORMATION intents for Wi-Fi, Bluetooth, Hotspot,
Airplane Mode, Volume, Display Brightness, WhatsApp Compound Chat Navigation, Single-Step WhatsApp Message Sending,
WhatsApp Video Calling, Spotify Song Playback, and Testing.
Supports explicit application variant resolution ('whatsapp' vs 'whatsapp beta', 'spotify').
"""

import re
import logging
from dataclasses import dataclass
from typing import Optional, Tuple

logger = logging.getLogger("ECHO.CommandParser")

# Confidence threshold required to execute a system command
CONFIDENCE_THRESHOLD = 0.70


@dataclass
class IntentResult:
    """Structured result returned by the Intent-Based Natural Language Parser."""
    intent: str
    target: Optional[str] = None
    param: Optional[str] = None
    contact: Optional[str] = None
    message: Optional[str] = None
    song: Optional[str] = None
    application: Optional[str] = None  # 'spotify', 'whatsapp', or 'whatsapp beta'
    file_path: Optional[str] = None
    liked_songs: bool = False
    confidence: float = 0.0
    is_command: bool = False
    raw_input: str = ""

    # Compatibility properties for existing dispatcher
    @property
    def app_name(self) -> Optional[str]:
        return self.application or self.target


def clean_contact_and_app(contact_raw: str) -> Tuple[str, str]:
    """
    Strips trailing suffixes like 'chat in whatsapp beta', 'chat on whatsapp', 'on whatsapp beta', 'on whatsapp', etc.
    Detects 'whatsapp beta' and common misspellings BEFORE normal 'whatsapp'.
    Returns (cleaned_contact_name, detected_app_variant).
    """
    text = contact_raw.strip()
    app_variant = "whatsapp"

    beta_regex = r"(?i)\b(?:what'?s?\s*app\s*beta|whatapp\s*beta|watsapp\s*beta|whatsappbeta)\b"
    wa_regex = r"(?i)\b(?:what'?s?\s*app|whatapp|watsapp)\b"

    if re.search(beta_regex, text) or re.search(r"(?i)\bbeta\b", text):
        app_variant = "whatsapp beta"
    elif re.search(wa_regex, text):
        app_variant = "whatsapp"

    # Strip prepositional & application suffixes in strict order (BETA FIRST!)
    patterns_to_strip = [
        r"\s*(?:chat\s+)?(?:in|on)\s+(?:what'?s?\s*app\s*beta|whatapp\s*beta|watsapp\s*beta|whatsappbeta)$",
        r"\s+(?:what'?s?\s*app\s*beta|whatapp\s*beta|watsapp\s*beta|whatsappbeta)$",
        r"\s*(?:chat\s+)?(?:in|on)\s+(?:what'?s?\s*app|whatapp|watsapp)$",
        r"\s+(?:what'?s?\s*app|whatapp|watsapp)$",
        r"\s+chat$",
        r"\s+(?:in|on)$",
    ]

    for p in patterns_to_strip:
        text = re.sub(p, "", text, flags=re.IGNORECASE).strip()

    return text.strip(), app_variant


def strip_polite_prefix(text: str) -> str:
    """Strips leading polite phrases (please, can you, could you, kindly, hey echo) from the start of the string."""
    pattern = r"^(?:(?:can|could|would|will)\s+you\s+(?:please\s+)?|(?:please|kindly|hey\s+echo|echo)\s+)+"
    return re.sub(pattern, "", text, flags=re.IGNORECASE).strip()


class TextNormalizer:
    """Normalizes raw input strings while preserving key prepositions ('to', 'in', 'on') and targets."""

    # CRITICAL: 'to', 'me', and 'you' MUST NOT be stripped so prepositional phrases and contact targets remain intact
    FILLER_WORDS = {
        "please", "can", "could", "would", "my", "the", "a", "an",
        "this", "that", "kindly", "hey", "echo",
        "i want to", "can you", "could you", "would you", "tell me", "explain"
    }

    PUNCTUATION_REGEX = re.compile(r"[^\w\s%']")

    @classmethod
    def normalize(cls, text: str) -> str:
        if not text:
            return ""

        clean = text.lower().strip()
        clean = cls.PUNCTUATION_REGEX.sub(" ", clean)

        for phrase in ("i want to use", "i want to open", "i want to", "can you please", "could you please", "can you", "could you", "would you", "for me"):
            clean = clean.replace(phrase, " ")

        tokens = clean.split()
        filtered_tokens = [t for t in tokens if t not in cls.FILLER_WORDS]
        normalized_result = " ".join(filtered_tokens).strip()
        return normalized_result if normalized_result else clean


class CommandParser:
    """Intent-Based Natural Language Parser Engine."""

    KNOWN_WEBSITES = {
        "youtube": "https://www.youtube.com",
        "google": "https://www.google.com",
        "github": "https://www.github.com",
        "gmail": "https://mail.google.com",
        "chatgpt": "https://chat.openai.com",
        "reddit": "https://www.reddit.com",
        "twitter": "https://www.twitter.com",
        "x": "https://www.x.com",
    }

    def __init__(self, confidence_threshold: float = CONFIDENCE_THRESHOLD) -> None:
        self.threshold = confidence_threshold

    def _log_result(self, res: IntentResult) -> None:
        logger.info(
            f"[PARSER] intent={res.intent}, "
            f"target={res.target}, "
            f"param={res.param}, "
            f"file_path={res.file_path}, "
            f"contact={res.contact}, "
            f"message={res.message}, "
            f"song={res.song}, "
            f"application={res.application}, "
            f"is_command={res.is_command}, "
            f"confidence={res.confidence}"
        )

    def parse(self, raw_input: str) -> IntentResult:
        if not raw_input or not raw_input.strip():
            res = IntentResult(intent="UNKNOWN", confidence=0.0, is_command=False, raw_input=raw_input)
            self._log_result(res)
            return res

        normalized = TextNormalizer.normalize(raw_input)
        lower_raw = raw_input.lower().strip()
        polite_raw = strip_polite_prefix(lower_raw)
        case_raw = strip_polite_prefix(raw_input.strip())

        # =========================================================================
        # GREETING DETECTION STAGE (Prevents greetings from becoming OPEN_APP)
        # =========================================================================
        GREETINGS = {
            "hello", "hi", "hey", "hlo", "helo",
            "good morning", "good afternoon", "good evening",
            "how are you", "what's up", "whats up", "sup", "yo",
            "hello echo", "hi echo", "hey echo", "good morning echo",
            "good afternoon echo", "good evening echo", "how are you echo"
        }

        clean_lower = re.sub(r"[^\w\s]", "", lower_raw).strip()
        if normalized in GREETINGS or clean_lower in GREETINGS:
            res = IntentResult(intent="AI_CHAT", confidence=1.0, is_command=False, raw_input=raw_input)
            self._log_result(res)
            return res

        # =========================================================================
        # 0. SPOTIFY PLAY SONG INTENT (Evaluated FIRST)
        # =========================================================================
        resume_phrases = {
            "play song", "play a song", "play music",
            "play song on spotify", "play a song on spotify", "play music on spotify"
        }

        if normalized in resume_phrases or lower_raw in resume_phrases or clean_lower in resume_phrases:
            res = IntentResult(
                intent="SPOTIFY_PLAY_SONG",
                target="spotify",
                param="RESUME_LIKED",
                song="RESUME_LIKED",
                application="spotify",
                liked_songs=True,
                confidence=0.98,
                is_command=True,
                raw_input=raw_input
            )
            self._log_result(res)
            return res

        liked_phrases = [
            "play liked songs", "liked songs", "my liked songs",
            "from liked songs", "in liked songs", "from my liked songs",
            "from favourites", "from favorites", "from saved songs",
            "in my liked songs", "in favourites", "in favorites"
        ]

        is_liked = any(p in normalized for p in liked_phrases) or any(p in lower_raw for p in liked_phrases)

        spotify_patterns = [
            r"play\s+(?:the\s+)?(?:song\s+)?[\"']?(?P<song>.+?)[\"']?\s+(?:from|in)\s+(?:my\s+)?(?:liked\s+songs|favourites|favorites|saved\s+songs)(?:\s+(?:on|in)\s+spotify)?$",
            r"play\s+(?:the\s+)?(?:song\s+)?[\"']?(?P<song>.+?)[\"']?\s+(?:on|in)\s+spotify(?:\s+(?:from|in)\s+(?:my\s+)?(?:liked\s+songs|favourites|favorites|saved\s+songs))?$",
            r"play\s+(?:the\s+)?(?:song\s+)?[\"']?(?P<song>.+?)[\"']?\s+(?:on|in)\s+spotify$",
            r"spotify\s+(?:play\s+)?(?:the\s+)?(?:song\s+)?[\"']?(?P<song>.+?)[\"']?$",
            r"play\s+[\"']?(?P<song>.+?)[\"']?\s+spotify$",
        ]

        for pattern in spotify_patterns:
            m = re.search(pattern, polite_raw) or re.search(pattern, lower_raw) or re.search(pattern, normalized)
            if m:
                song_name = m.group("song").strip()
                for p in liked_phrases + ["on spotify", "in spotify", "spotify"]:
                    song_name = re.sub(r"(?i)\s*" + re.escape(p) + r"$", "", song_name).strip()

                if song_name and song_name.lower() not in ("spotify", "liked songs"):
                    res = IntentResult(
                        intent="SPOTIFY_PLAY_SONG",
                        target="spotify",
                        param=song_name,
                        song=song_name,
                        application="spotify",
                        liked_songs=is_liked,
                        confidence=0.98,
                        is_command=True,
                        raw_input=raw_input
                    )
                    self._log_result(res)
                    return res

        # =========================================================================
        # 1. WHATSAPP VIDEO CALL & VOICE CALL INTENTS (Evaluated BEFORE generic OPEN_APP)
        # =========================================================================
        APP_BETA_PAT = r"what'?s?\s*app\s*beta|whatapp\s*beta|watsapp\s*beta|whatsappbeta"
        APP_WA_PAT = r"what'?s?\s*app|whatapp|watsapp"
        APP_VAR_PAT = f"(?:{APP_BETA_PAT}|{APP_WA_PAT})"

        wa_voice_patterns = [
            r"(?:start\s+a\s+)?(?:voice|audio)\s+call\s+(?:with\s+)?(?P<contact>.+?)(?:\s+(?:on|in)\s+(?P<app>" + APP_VAR_PAT + r")|\s+(?P<app2>" + APP_VAR_PAT + r"))?$",
            r"(?:voice|audio)\s+call\s+(?P<contact>.+?)\s+(?:on|in)\s+(?P<app>" + APP_VAR_PAT + r")$",
            r"(?:voice|audio)\s+call\s+(?P<contact>.+?)\s+(?P<app>" + APP_VAR_PAT + r")$",
        ]

        for pattern in wa_voice_patterns:
            m = re.search(pattern, polite_raw) or re.search(pattern, lower_raw) or re.search(pattern, normalized)
            if m:
                contact_raw = m.group("contact").strip()
                matched_app = m.groupdict().get("app") or m.groupdict().get("app2")
                clean_contact, inferred_app = clean_contact_and_app(contact_raw)
                final_app = matched_app.lower().strip() if matched_app else inferred_app
                if re.search(r"\bbeta\b", raw_input, re.IGNORECASE) or re.search(r"\bbeta\b", final_app, re.IGNORECASE):
                    final_app = "whatsapp beta"
                elif re.search(r"whatsapp|what'?s?\s*app", final_app, re.IGNORECASE):
                    final_app = "whatsapp"

                if clean_contact and clean_contact not in ("whatsapp", "whatsapp beta"):
                    res = IntentResult(
                        intent="WHATSAPP_VOICE_CALL",
                        target=clean_contact,
                        param=clean_contact,
                        contact=clean_contact,
                        application=final_app,
                        confidence=0.98,
                        is_command=True,
                        raw_input=raw_input
                    )
                    self._log_result(res)
                    return res

        wa_video_patterns = [
            r"(?:start\s+a\s+)?video\s+call\s+(?:with\s+)?(?P<contact>.+?)(?:\s+(?:on|in)\s+(?P<app>" + APP_VAR_PAT + r")|\s+(?P<app2>" + APP_VAR_PAT + r"))?$",
            r"call\s+(?P<contact>.+?)\s+(?:on|in)\s+(?P<app>" + APP_VAR_PAT + r")$",
            r"(?:video\s+)?call\s+(?P<contact>.+?)\s+(?P<app>" + APP_VAR_PAT + r")$",
        ]

        for pattern in wa_video_patterns:
            m = re.search(pattern, polite_raw) or re.search(pattern, lower_raw) or re.search(pattern, normalized)
            if m:
                contact_raw = m.group("contact").strip()
                matched_app = m.groupdict().get("app") or m.groupdict().get("app2")
                clean_contact, inferred_app = clean_contact_and_app(contact_raw)
                final_app = matched_app.lower().strip() if matched_app else inferred_app
                if re.search(r"\bbeta\b", raw_input, re.IGNORECASE) or re.search(r"\bbeta\b", final_app, re.IGNORECASE):
                    final_app = "whatsapp beta"
                elif re.search(r"whatsapp|what'?s?\s*app", final_app, re.IGNORECASE):
                    final_app = "whatsapp"

                if clean_contact and clean_contact not in ("whatsapp", "whatsapp beta"):
                    res = IntentResult(
                        intent="WHATSAPP_VIDEO_CALL",
                        target=clean_contact,
                        param=clean_contact,
                        contact=clean_contact,
                        application=final_app,
                        confidence=0.98,
                        is_command=True,
                        raw_input=raw_input
                    )
                    self._log_result(res)
                    return res

        # =========================================================================
        # 2. WHATSAPP SEND MESSAGE INTENT (Explicit Variant & Contact Extraction)
        # =========================================================================
        send_msg_patterns = [
            # Compound patterns with app at the front:
            # open [whatsapp [beta]] and send/give [a] message <msg> to <contact>
            r"^(?:(?:can|could|would|will)\s+you\s+(?:please\s+)?|(?:please|kindly|hey\s+echo|echo)\s+)?(?:open|launch|start)?\s*(?P<app>" + APP_VAR_PAT + r")\s+(?:and\s+)?(?:send|give)\s+(?:a\s+)?(?:message\s+)?[\"']?(?P<msg>.+?)[\"']?\s+to\s+(?P<contact>.+?)(?:\s+chat)?$",
            # open [whatsapp [beta]] and send/give [a] message to <contact> saying/with <msg>
            r"^(?:(?:can|could|would|will)\s+you\s+(?:please\s+)?|(?:please|kindly|hey\s+echo|echo)\s+)?(?:open|launch|start)?\s*(?P<app>" + APP_VAR_PAT + r")\s+(?:and\s+)?(?:send|give)\s+(?:a\s+)?(?:message\s+to|tell)\s+(?P<contact>.+?)\s+(?:saying|with)\s+[\"']?(?P<msg>.+?)[\"']?$",
            # in/on [whatsapp [beta]] send/give [a] message <msg> to <contact>
            r"^(?:(?:can|could|would|will)\s+you\s+(?:please\s+)?|(?:please|kindly|hey\s+echo|echo)\s+)?(?:in|on)\s+(?P<app>" + APP_VAR_PAT + r")\s+(?:and\s+)?(?:send|give)\s+(?:a\s+)?(?:message\s+)?[\"']?(?P<msg>.+?)[\"']?\s+to\s+(?P<contact>.+?)(?:\s+chat)?$",
            # Standard patterns:
            r"(?:give|send)\s+(?:a\s+)?message\s+[\"']?(?P<msg>.+?)[\"']?\s+to\s+(?P<contact>.+?)(?:\s+chat)?(?:\s+(?:in|on)\s+(?P<app>" + APP_VAR_PAT + r"))?$",
            r"send\s+[\"']?(?P<msg>.+?)[\"']?\s+to\s+(?P<contact>.+?)(?:\s+chat)?(?:\s+(?:in|on)\s+(?P<app>" + APP_VAR_PAT + r"))?$",
            r"(?:give|send)\s+(?:a\s+)?message\s+to\s+(?P<contact>.+?)\s+(?:saying|with)\s+[\"']?(?P<msg>.+?)[\"']?(?:\s+(?:in|on)\s+(?P<app>" + APP_VAR_PAT + r"))?$",
            r"(?:give|send)\s+(?:a\s+)?message\s+to\s+(?P<contact>.+?)(?:\s+(?:in|on)\s+(?P<app>" + APP_VAR_PAT + r"))?\s+(?:saying|with)\s+[\"']?(?P<msg>.+?)[\"']?$",
            r"message\s+(?P<contact>.+?)\s+(?:on|in)\s+(?P<app>" + APP_VAR_PAT + r")\s+(?:saying|with)\s+[\"']?(?P<msg>.+?)[\"']?$",
            r"tell\s+(?P<contact>.+?)\s+(?:on|in)\s+(?P<app>" + APP_VAR_PAT + r")\s+[\"']?(?P<msg>.+?)[\"']?$",
            r"send\s+[\"']?(?P<msg>.+?)[\"']?\s+to\s+(?P<contact>.+?)\s+(?P<app>" + APP_VAR_PAT + r")$",
        ]

        for pattern in send_msg_patterns:
            m = re.search(pattern, polite_raw) or re.search(pattern, lower_raw) or re.search(pattern, normalized)
            if m:
                msg = m.group("msg").strip()
                contact_raw = m.group("contact").strip()
                matched_app = m.groupdict().get("app")

                clean_contact, inferred_app = clean_contact_and_app(contact_raw)
                final_app = matched_app.lower().strip() if matched_app else inferred_app
                if re.search(r"\bbeta\b", raw_input, re.IGNORECASE) or re.search(r"\bbeta\b", final_app, re.IGNORECASE):
                    final_app = "whatsapp beta"
                elif re.search(r"whatsapp|what'?s?\s*app", final_app, re.IGNORECASE):
                    final_app = "whatsapp"

                if msg and clean_contact and clean_contact not in ("whatsapp", "whatsapp beta"):
                    res = IntentResult(
                        intent="WHATSAPP_SEND_MESSAGE",
                        target=clean_contact,
                        param=msg,
                        contact=clean_contact,
                        message=msg,
                        application=final_app,
                        confidence=0.98,
                        is_command=True,
                        raw_input=raw_input
                    )
                    self._log_result(res)
                    return res

        # =========================================================================
        # 2b. WEB SEARCH & TOPIC INFORMATION INTENT (Runs headlessly on backend)
        # =========================================================================
        SYS_HARDWARE_KEYWORDS = {
            "battery", "cpu", "ram", "memory", "disk", "wifi", "wi fi",
            "bluetooth", "brightness", "volume", "sound", "app", "apps"
        }
        SEARCH_PATTERNS = [
            r"^(?:(?:can|could|would|will)\s+you\s+(?:please\s+)?|(?:please|kindly|hey\s+echo|echo)\s+)?(?:what\s+is|what's|whats|who\s+is|who\s+was|who's|tell\s+me\s+about|search\s+for|search\s+about|search\s+the\s+web\s+for|search\s+internet\s+for|look\s+up|explain)\s+(?:a\s+|an\s+|the\s+)?[\"']?(?P<topic>.+?)[\"']?$",
            r"^(?:(?:can|could|would|will)\s+you\s+(?:please\s+)?|(?:please|kindly|hey\s+echo|echo)\s+)?(?:get|give\s+me|find)\s+(?:some\s+)?information\s+(?:about|on)\s+(?:a\s+|an\s+|the\s+)?[\"']?(?P<topic>.+?)[\"']?$",
        ]

        is_hw_inquiry = any(k in normalized for k in SYS_HARDWARE_KEYWORDS)
        if not is_hw_inquiry:
            for s_pat in SEARCH_PATTERNS:
                m_search = re.match(s_pat, case_raw, re.IGNORECASE) or re.match(s_pat, raw_input, re.IGNORECASE) or re.match(s_pat, polite_raw, re.IGNORECASE) or re.match(s_pat, lower_raw, re.IGNORECASE)
                if m_search:
                    topic = m_search.group("topic").strip().strip("\"'").strip()
                    if topic.lower() not in ("your name", "you", "echo", "my name", "the time", "time", "the date", "date"):
                        res = IntentResult(
                            intent="WEB_SEARCH",
                            target=topic,
                            param=topic,
                            confidence=0.98,
                            is_command=True,
                            raw_input=raw_input
                        )
                        self._log_result(res)
                        return res

        # Direct Question Filter -> Route to AI Chat
        if lower_raw.startswith(("how ", "why ", "when ", "where ")):
            if not any(k in normalized for k in SYS_HARDWARE_KEYWORDS):
                res = IntentResult(intent="AI_CHAT", confidence=0.0, is_command=False, raw_input=raw_input)
                self._log_result(res)
                return res

        # 0. Check TEST commands
        if normalized == "test whatsapp input":
            res = IntentResult(intent="TEST_WHATSAPP_INPUT", confidence=0.99, is_command=True, raw_input=raw_input)
            self._log_result(res)
            return res

        # 1. Check LIST_APPS Intent
        if normalized in ("list apps", "show apps", "list applications", "show applications", "apps list"):
            res = IntentResult(intent="LIST_APPS", confidence=0.99, is_command=True, raw_input=raw_input)
            self._log_result(res)
            return res

        # 1b. Check VOICE SETTINGS Intents (List & Change)
        voice_list_patterns = [
            r"^(?:(?:can|could|would|will)\s+you\s+(?:please\s+)?|(?:please|kindly|hey\s+echo|echo)\s+)?(?:list|show(?:\s+me)?|get|tell\s+me|display|what\s+are)\s+(?:all\s+)?(?:the\s+)?(?:available\s+)?voices?(?:\s+list)?$",
            r"^(?:(?:can|could|would|will)\s+you\s+(?:please\s+)?|(?:please|kindly|hey\s+echo|echo)\s+)?(?:available\s+voices|voice\s+list|all\s+voices|voices|voice)$",
            r"^(?:(?:can|could|would|will)\s+you\s+(?:please\s+)?|(?:please|kindly|hey\s+echo|echo)\s+)?what\s+voices?\s+(?:do\s+you\s+have|are\s+there|can\s+i\s+use|are\s+available)$",
            r"^(?:(?:can|could|would|will)\s+you\s+(?:please\s+)?|(?:please|kindly|hey\s+echo|echo)\s+)?list\s+(?:of\s+)?voices?$",
        ]
        for vlp in voice_list_patterns:
            if re.match(vlp, polite_raw, re.IGNORECASE) or re.match(vlp, lower_raw, re.IGNORECASE) or re.match(vlp, normalized):
                res = IntentResult(intent="LIST_VOICES", confidence=0.98, is_command=True, raw_input=raw_input)
                self._log_result(res)
                return res

        voice_change_patterns = [
            r"^(?:(?:can|could|would|will)\s+you\s+(?:please\s+)?|(?:please|kindly|hey\s+echo|echo)\s+)?(?:change|switch|set)\s+(?:the\s+)?voice\s+(?:to\s+)?(?P<vname>.+?)$",
            r"^(?:(?:can|could|would|will)\s+you\s+(?:please\s+)?|(?:please|kindly|hey\s+echo|echo)\s+)?use\s+(?:the\s+)?(?P<vname>male|female|david|zira)\s+voice$",
            r"^(?:(?:can|could|would|will)\s+you\s+(?:please\s+)?|(?:please|kindly|hey\s+echo|echo)\s+)?(?P<vname>male|female|david|zira)\s+voice$",
        ]
        for vcp in voice_change_patterns:
            m_vcp = re.match(vcp, polite_raw, re.IGNORECASE) or re.match(vcp, lower_raw, re.IGNORECASE)
            if m_vcp:
                v_choice = m_vcp.group("vname").strip()
                res = IntentResult(intent="CHANGE_VOICE", target=v_choice, param=v_choice, confidence=0.98, is_command=True, raw_input=raw_input)
                self._log_result(res)
                return res

        # 2. Check WI-FI CONTROL Intents
        disable_wifi_phrases = (
            "turn off wifi", "disable wifi", "switch off wifi", "disconnect wifi",
            "turn wifi off", "disable wireless", "disconnect from wifi", "switch wifi off", "off wifi"
        )
        if any(w in normalized for w in disable_wifi_phrases):
            res = IntentResult(intent="DISABLE_WIFI", target="wifi", confidence=0.98, is_command=True, raw_input=raw_input)
            self._log_result(res)
            return res

        enable_wifi_phrases = (
            "turn on wifi", "enable wifi", "switch on wifi", "connect wifi",
            "turn wifi on", "enable wireless", "switch wifi on", "on wifi"
        )
        if any(w in normalized for w in enable_wifi_phrases):
            res = IntentResult(intent="ENABLE_WIFI", target="wifi", confidence=0.98, is_command=True, raw_input=raw_input)
            self._log_result(res)
            return res

        # 3. Check WI-FI INFORMATION Intents
        wifi_info_phrases = (
            "what wifi am i connected to", "wifi status", "internet status",
            "current wifi", "connected network", "wifi name", "ssid"
        )
        if any(w in normalized for w in wifi_info_phrases) or (normalized == "wifi"):
            res = IntentResult(intent="GET_WIFI_STATUS", target="wifi", confidence=0.95, is_command=True, raw_input=raw_input)
            self._log_result(res)
            return res

        # 4. Check BLUETOOTH CONTROL & INFO Intents
        disable_bt_phrases = ("turn off bluetooth", "disable bluetooth", "turn bluetooth off", "off bluetooth")
        if any(w in normalized for w in disable_bt_phrases):
            res = IntentResult(intent="DISABLE_BLUETOOTH", target="bluetooth", confidence=0.98, is_command=True, raw_input=raw_input)
            self._log_result(res)
            return res

        enable_bt_phrases = ("turn on bluetooth", "enable bluetooth", "turn bluetooth on", "on bluetooth")
        if any(w in normalized for w in enable_bt_phrases):
            res = IntentResult(intent="ENABLE_BLUETOOTH", target="bluetooth", confidence=0.98, is_command=True, raw_input=raw_input)
            self._log_result(res)
            return res

        bt_info_phrases = ("bluetooth status", "is bluetooth on", "bluetooth info", "bluetooth status query")
        if any(w in normalized for w in bt_info_phrases) or (normalized == "bluetooth"):
            res = IntentResult(intent="GET_BLUETOOTH_STATUS", target="bluetooth", confidence=0.95, is_command=True, raw_input=raw_input)
            self._log_result(res)
            return res

        # 5. Check AIRPLANE MODE Intents
        if any(w in normalized for w in ("enable airplane mode", "turn on airplane mode", "airplane mode on")):
            res = IntentResult(intent="ENABLE_AIRPLANE_MODE", confidence=0.97, is_command=True, raw_input=raw_input)
            self._log_result(res)
            return res
        if any(w in normalized for w in ("disable airplane mode", "turn off airplane mode", "airplane mode off")):
            res = IntentResult(intent="DISABLE_AIRPLANE_MODE", confidence=0.97, is_command=True, raw_input=raw_input)
            self._log_result(res)
            return res
        if any(w in normalized for w in ("toggle airplane mode", "airplane mode")):
            res = IntentResult(intent="TOGGLE_AIRPLANE_MODE", confidence=0.96, is_command=True, raw_input=raw_input)
            self._log_result(res)
            return res

        # 6. Check HOTSPOT Intents
        if any(w in normalized for w in ("turn on hotspot", "enable hotspot", "start hotspot", "hotspot on")):
            res = IntentResult(intent="ENABLE_HOTSPOT", confidence=0.97, is_command=True, raw_input=raw_input)
            self._log_result(res)
            return res
        if any(w in normalized for w in ("turn off hotspot", "disable hotspot", "stop hotspot", "hotspot off")):
            res = IntentResult(intent="DISABLE_HOTSPOT", confidence=0.97, is_command=True, raw_input=raw_input)
            self._log_result(res)
            return res

        # 7. Check BRIGHTNESS Intents
        if any(w in normalized for w in ("brightness status", "current brightness", "display brightness", "screen brightness")):
            res = IntentResult(intent="GET_BRIGHTNESS", confidence=0.95, is_command=True, raw_input=raw_input)
            self._log_result(res)
            return res

        abs_bright_patterns = [
            r"(?:set|change|make|turn|adjust|decrease|increase|lower|raise)\s+(?:the\s+)?brightness\s+(?:to|at|level)?\s*(\d+)\s*(?:%|percent)?",
            r"(?:set|change|make|turn|adjust)\s+brightness\s+(\d+)\s*(?:%|percent)?",
            r"\bbrightness\s*(?:to|at|level)?\s*(\d+)\s*(?:%|percent)?\b",
            r"\b(\d+)\s*(?:%|percent)\s*brightness\b",
        ]
        for pattern in abs_bright_patterns:
            bright_match = re.search(pattern, normalized)
            if bright_match:
                try:
                    val = int(bright_match.group(1))
                    clamped_val = max(0, min(100, val))
                    res = IntentResult(intent="SET_BRIGHTNESS", param=str(clamped_val), confidence=0.96, is_command=True, raw_input=raw_input)
                    self._log_result(res)
                    return res
                except ValueError:
                    pass

        if any(w in normalized for w in ("increase brightness", "brightness up", "brighter", "make screen brighter", "raise brightness")):
            res = IntentResult(intent="INCREASE_BRIGHTNESS", confidence=0.95, is_command=True, raw_input=raw_input)
            self._log_result(res)
            return res

        if any(w in normalized for w in ("lower brightness", "decrease brightness", "brightness down", "dimmer", "make screen dimmer")):
            res = IntentResult(intent="DECREASE_BRIGHTNESS", confidence=0.95, is_command=True, raw_input=raw_input)
            self._log_result(res)
            return res

        if normalized == "brightness":
            res = IntentResult(intent="GET_BRIGHTNESS", confidence=0.90, is_command=True, raw_input=raw_input)
            self._log_result(res)
            return res

        # 8. Check POWER Intents
        if any(w in normalized for w in ("lock pc", "lock computer", "lock laptop", "lock screen", "secure pc", "secure laptop")):
            res = IntentResult(intent="LOCK_PC", confidence=0.98, is_command=True, raw_input=raw_input)
            self._log_result(res)
            return res

        if any(w in normalized for w in ("shutdown pc", "shutdown computer", "turn off laptop", "power off computer", "switch off pc", "shutdown windows")):
            res = IntentResult(intent="SHUTDOWN_PC", confidence=0.98, is_command=True, raw_input=raw_input)
            self._log_result(res)
            return res

        if any(w in normalized for w in ("restart pc", "restart computer", "reboot pc", "reboot laptop", "restart windows")):
            res = IntentResult(intent="RESTART_PC", confidence=0.98, is_command=True, raw_input=raw_input)
            self._log_result(res)
            return res

        if any(w in normalized for w in ("sleep pc", "sleep laptop", "sleep computer", "put laptop to sleep", "put computer to sleep", "suspend computer")):
            res = IntentResult(intent="SLEEP_PC", confidence=0.98, is_command=True, raw_input=raw_input)
            self._log_result(res)
            return res

        if any(w in normalized for w in ("hibernate pc", "hibernate laptop", "hibernate computer")):
            res = IntentResult(intent="HIBERNATE_PC", confidence=0.98, is_command=True, raw_input=raw_input)
            self._log_result(res)
            return res

        # 9. Check SCREENSHOT Intents
        if any(w in normalized for w in ("take screenshot", "capture screen", "screen capture", "save screenshot", "capture display")):
            res = IntentResult(intent="TAKE_SCREENSHOT", confidence=0.97, is_command=True, raw_input=raw_input)
            self._log_result(res)
            return res

        if any(w in normalized for w in ("open screenshot folder", "show screenshots", "screenshot folder")):
            res = IntentResult(intent="OPEN_SCREENSHOT_FOLDER", confidence=0.97, is_command=True, raw_input=raw_input)
            self._log_result(res)
            return res

        # 10. Check RECYCLE BIN Intent
        if any(w in normalized for w in ("empty recycle bin", "clear recycle bin", "empty trash")):
            res = IntentResult(intent="EMPTY_RECYCLE_BIN", confidence=0.98, is_command=True, raw_input=raw_input)
            self._log_result(res)
            return res

        # 11. Check SYSTEM INFORMATION Intents
        if "battery" in normalized:
            res = IntentResult(intent="GET_BATTERY", target="battery", confidence=0.95, is_command=True, raw_input=raw_input)
            self._log_result(res)
            return res
        if "cpu" in normalized:
            res = IntentResult(intent="GET_CPU", target="cpu", confidence=0.95, is_command=True, raw_input=raw_input)
            self._log_result(res)
            return res
        if "ram" in normalized or "memory" in normalized:
            res = IntentResult(intent="GET_RAM", target="ram", confidence=0.95, is_command=True, raw_input=raw_input)
            self._log_result(res)
            return res
        if "disk" in normalized or "storage" in normalized:
            res = IntentResult(intent="GET_DISK", target="disk", confidence=0.95, is_command=True, raw_input=raw_input)
            self._log_result(res)
            return res
        if "gpu" in normalized or "graphics" in normalized:
            res = IntentResult(intent="GET_GPU", target="gpu", confidence=0.95, is_command=True, raw_input=raw_input)
            self._log_result(res)
            return res
        if "ip" in normalized or "ip address" in normalized:
            res = IntentResult(intent="GET_IP", target="ip", confidence=0.95, is_command=True, raw_input=raw_input)
            self._log_result(res)
            return res

        # 12. Check VOLUME Intents
        if "unmute" in normalized:
            res = IntentResult(intent="UNMUTE_VOLUME", confidence=0.96, is_command=True, raw_input=raw_input)
            self._log_result(res)
            return res
        if "mute" in normalized:
            res = IntentResult(intent="MUTE_VOLUME", confidence=0.96, is_command=True, raw_input=raw_input)
            self._log_result(res)
            return res

        abs_vol_patterns = [
            r"(?:decrease|increase|lower|raise|set|change|make|turn|adjust)\s+(?:the\s+)?volume\s+(?:to|at|level)?\s*(\d+)\s*(?:%|percent)?",
            r"(?:set|change|make|turn|adjust)\s+volume\s+(\d+)\s*(?:%|percent)?",
            r"\bvolume\s*(?:to|at|level)?\s*(\d+)\s*(?:%|percent)?\b",
            r"\b(\d+)\s*(?:%|percent)\s*volume\b",
        ]

        for pattern in abs_vol_patterns:
            vol_match = re.search(pattern, normalized)
            if vol_match:
                try:
                    val = int(vol_match.group(1))
                    clamped_val = max(0, min(100, val))
                    res = IntentResult(intent="SET_VOLUME", param=str(clamped_val), confidence=0.96, is_command=True, raw_input=raw_input)
                    self._log_result(res)
                    return res
                except ValueError:
                    pass

        if any(w in normalized for w in ("increase volume", "volume up", "louder", "make it louder", "raise volume")):
            res = IntentResult(intent="VOLUME_UP", confidence=0.95, is_command=True, raw_input=raw_input)
            self._log_result(res)
            return res

        if any(w in normalized for w in ("lower volume", "decrease volume", "volume down", "quieter", "make it quieter")):
            res = IntentResult(intent="VOLUME_DOWN", confidence=0.95, is_command=True, raw_input=raw_input)
            self._log_result(res)
            return res

        # 13. Check FILE COMMANDS
        file_create = re.search(r"^(?:create|make|new)\s+folder\s+(.+)$", normalized)
        if file_create:
            res = IntentResult(intent="FILE_CREATE_FOLDER", target=file_create.group(1).strip(), confidence=0.92, is_command=True, raw_input=raw_input)
            self._log_result(res)
            return res

        file_del = re.search(r"^(?:delete|remove)\s+(?:file\s+)?(.+)$", normalized)
        if file_del and not any(w in normalized for w in ("chrome", "vscode", "app")):
            res = IntentResult(intent="FILE_DELETE", target=file_del.group(1).strip(), confidence=0.90, is_command=True, raw_input=raw_input)
            self._log_result(res)
            return res

        # 14. Check OPEN_WEBSITE Intent
        for site_key, site_url in self.KNOWN_WEBSITES.items():
            if normalized == f"open {site_key}" or normalized == site_key:
                res = IntentResult(intent="OPEN_WEBSITE", target=site_url, confidence=0.95, is_command=True, raw_input=raw_input)
                self._log_result(res)
                return res

        if ".com" in normalized or ".org" in normalized or ".io" in normalized or "http" in normalized:
            url_match = re.search(r"(https?://\S+|\b\w+\.(?:com|org|io|net)\b)", normalized)
            if url_match:
                res = IntentResult(intent="OPEN_WEBSITE", target=url_match.group(1), confidence=0.94, is_command=True, raw_input=raw_input)
                self._log_result(res)
                return res

        # 15. Check WINDOW CONTROLS
        if normalized in ("minimize all", "minimize all windows", "minimize windows", "minimize everything"):
            res = IntentResult(intent="MINIMIZE_ALL", confidence=0.96, is_command=True, raw_input=raw_input)
            self._log_result(res)
            return res

        if normalized in ("show desktop", "desktop", "go to desktop", "display desktop"):
            res = IntentResult(intent="SHOW_DESKTOP", confidence=0.96, is_command=True, raw_input=raw_input)
            self._log_result(res)
            return res

        if normalized in ("cascade windows", "cascade"):
            res = IntentResult(intent="CASCADE", confidence=0.95, is_command=True, raw_input=raw_input)
            self._log_result(res)
            return res

        if normalized in ("tile windows", "tile", "tile horizontally"):
            res = IntentResult(intent="TILE", confidence=0.95, is_command=True, raw_input=raw_input)
            self._log_result(res)
            return res

        m_min = re.search(r"^minimize\s+(.+)$", normalized)
        if m_min and normalized not in ("minimize all", "minimize all windows", "minimize windows", "minimize everything"):
            res = IntentResult(intent="MINIMIZE_APP", target=m_min.group(1).strip(), confidence=0.94, is_command=True, raw_input=raw_input)
            self._log_result(res)
            return res

        m_max = re.search(r"^maximize\s+(.+)$", normalized)
        if m_max:
            res = IntentResult(intent="MAXIMIZE_APP", target=m_max.group(1).strip(), confidence=0.94, is_command=True, raw_input=raw_input)
            self._log_result(res)
            return res

        m_res = re.search(r"^restore\s+(.+)$", normalized)
        if m_res:
            res = IntentResult(intent="RESTORE_APP", target=m_res.group(1).strip(), confidence=0.94, is_command=True, raw_input=raw_input)
            self._log_result(res)
            return res

        m_switch = re.search(r"^(?:switch to|bring|focus)\s+(.+)$", normalized)
        if m_switch:
            res = IntentResult(intent="BRING_TO_FRONT", target=m_switch.group(1).strip(), confidence=0.93, is_command=True, raw_input=raw_input)
            self._log_result(res)
            return res

        # 16. Check WHATSAPP COMPOUND CHAT INTENTS (Variant-Aware)
        wa_patterns = [
            r"(?:open|launch|start)\s+(?P<app>what'?s?\s*app\s*beta|what'?s?\s*app)\s+(?:and\s+)?(?:go to|open|search for|find|chat with)\s+(?P<contact>.+?)(?:\s+chat)?$",
            r"(?:go to|open|search for|chat with)\s+(?P<contact>.+?)(?:\s+chat)?\s+(?:on|in)\s+(?P<app>what'?s?\s*app\s*beta|what'?s?\s*app)$",
            r"^open\s+(?P<contact>.+?)'s\s+(?P<app>what'?s?\s*app\s*beta|what'?s?\s*app)(?:\s+chat)?$",
            r"^(?P<app>what'?s?\s*app\s*beta|what'?s?\s*app)\s+(?:go to|open|chat with)\s+(?P<contact>.+?)(?:\s+chat)?$",
        ]

        for wa_pat in wa_patterns:
            wa_match = re.search(wa_pat, polite_raw) or re.search(wa_pat, lower_raw) or re.search(wa_pat, normalized)
            if wa_match:
                contact_name = wa_match.group("contact").strip()
                matched_app = wa_match.groupdict().get("app", "whatsapp")
                clean_contact, inferred_app = clean_contact_and_app(contact_name)
                final_app = matched_app.lower().strip() if matched_app else inferred_app
                if re.search(r"\bbeta\b", raw_input, re.IGNORECASE) or re.search(r"\bbeta\b", final_app, re.IGNORECASE):
                    final_app = "whatsapp beta"
                elif re.search(r"whatsapp|what'?s?\s*app", final_app, re.IGNORECASE):
                    final_app = "whatsapp"
                if clean_contact and clean_contact not in ("whatsapp", "whatsapp beta"):
                    res = IntentResult(
                        intent="WHATSAPP_OPEN_CHAT",
                        target=clean_contact,
                        param=clean_contact,
                        contact=clean_contact,
                        application=final_app,
                        confidence=0.98,
                        is_command=True,
                        raw_input=raw_input
                    )
                    self._log_result(res)
                    return res

        # 16b. Check OPEN_FILE_AND_TYPE (e.g. 'open notepad and type "notepad check true" in file named "Activate.ps1"')
        POLITE_CMD_PREFIX = r"^(?:(?:can|could|would|will)\s+you\s+(?:please\s+)?|(?:please|kindly|hey\s+echo|echo)\s+)?"
        file_type_patterns = [
            # 1. Quoted text, quoted file: open <app> and type "<text>" in/to [file [named]] "<file>"
            rf"{POLITE_CMD_PREFIX}(?:open|launch|start|run)\s+(?P<app>\w+)\s+(?:and\s+)?(?:type|write)\s+[\"'](?P<text>.+?)[\"']\s+(?:in|into|to|on)\s+(?:the\s+)?(?:file(?:\s+named)?\s+)?[\"'](?P<file>[^\"']+)[\"']$",

            # 2. Quoted text, unquoted file after 'file' or 'file named': open <app> and type "<text>" in file [named] <file>
            rf"{POLITE_CMD_PREFIX}(?:open|launch|start|run)\s+(?P<app>\w+)\s+(?:and\s+)?(?:type|write)\s+[\"'](?P<text>.+?)[\"']\s+(?:in|into|to|on)\s+(?:the\s+)?file(?:\s+named)?\s+(?P<file>.+?)$",

            # 3. Quoted text, unquoted file with extension: open <app> and type "<text>" in <file.ext>
            rf"{POLITE_CMD_PREFIX}(?:open|launch|start|run)\s+(?P<app>\w+)\s+(?:and\s+)?(?:type|write)\s+[\"'](?P<text>.+?)[\"']\s+(?:in|into|to|on)\s+(?P<file>.+?\.\w{{1,5}})$",

            # 4. Unquoted text, quoted file: open <app> and type <text> in [file [named]] "<file>"
            rf"{POLITE_CMD_PREFIX}(?:open|launch|start|run)\s+(?P<app>\w+)\s+(?:and\s+)?(?:type|write)\s+(?P<text>.+?)\s+(?:in|into|to|on)\s+(?:the\s+)?(?:file(?:\s+named)?\s+)?[\"'](?P<file>[^\"']+)[\"']$",

            # 5. Unquoted text, unquoted file after 'file' or 'file named': open <app> and type <text> in file [named] <file>
            rf"{POLITE_CMD_PREFIX}(?:open|launch|start|run)\s+(?P<app>\w+)\s+(?:and\s+)?(?:type|write)\s+(?P<text>.+?)\s+(?:in|into|to|on)\s+(?:the\s+)?file(?:\s+named)?\s+(?P<file>.+?)$",

            # 6. open [the] file [named] "<file>" in <app> and type/write "<text>"
            rf"{POLITE_CMD_PREFIX}(?:open|launch)\s+(?:the\s+)?file(?:\s+named)?\s+[\"'](?P<file>[^\"']+)[\"']\s+(?:in|with)\s+(?P<app>\w+)\s+(?:and\s+)?(?:type|write)\s+[\"']?(?P<text>.+?)[\"']?$",
            rf"{POLITE_CMD_PREFIX}(?:open|launch)\s+(?:the\s+)?file(?:\s+named)?\s+(?P<file>\S+)\s+(?:in|with)\s+(?P<app>\w+)\s+(?:and\s+)?(?:type|write)\s+[\"']?(?P<text>.+?)[\"']?$",

            # 7. open [the] file [named] "<file>" and type/write "<text>"
            rf"{POLITE_CMD_PREFIX}(?:open|launch)\s+(?:the\s+)?file(?:\s+named)?\s+[\"'](?P<file>[^\"']+)[\"']\s+(?:and\s+)?(?:type|write)\s+[\"']?(?P<text>.+?)[\"']?$",
            rf"{POLITE_CMD_PREFIX}(?:open|launch)\s+(?:the\s+)?file(?:\s+named)?\s+(?P<file>\S+)\s+(?:and\s+)?(?:type|write)\s+[\"']?(?P<text>.+?)[\"']?$",

            # 8. type/write/append "<text>" in/into/to [the] [file [named]] "<file>"
            rf"{POLITE_CMD_PREFIX}(?:type|write|append)\s+[\"'](?P<text>.+?)[\"']\s+(?:in|into|to|on)\s+(?:the\s+)?(?:file(?:\s+named)?\s+)?[\"'](?P<file>[^\"']+)[\"']$",
            rf"{POLITE_CMD_PREFIX}(?:type|write|append)\s+[\"'](?P<text>.+?)[\"']\s+(?:in|into|to|on)\s+(?:the\s+)?file(?:\s+named)?\s+(?P<file>.+?)$",
            rf"{POLITE_CMD_PREFIX}(?:type|write|append)\s+(?P<text>.+?)\s+(?:in|into|to|on)\s+(?:the\s+)?(?:file(?:\s+named)?\s+)?[\"'](?P<file>[^\"']+)[\"']$",
            rf"{POLITE_CMD_PREFIX}(?:type|write|append)\s+(?P<text>.+?)\s+(?:in|into|to|on)\s+(?:the\s+)?file(?:\s+named)?\s+(?P<file>.+?)$",
        ]

        for p in file_type_patterns:
            m_file_type = re.match(p, case_raw, re.IGNORECASE) or re.match(p, raw_input, re.IGNORECASE) or re.match(p, polite_raw, re.IGNORECASE) or re.match(p, lower_raw, re.IGNORECASE)
            if m_file_type:
                gd = m_file_type.groupdict()
                app_target = gd.get("app") or "notepad"
                type_content = gd["text"].strip().strip("\"'").strip()
                file_target = gd["file"].strip().strip("\"'").strip()
                if file_target and type_content:
                    res = IntentResult(
                        intent="OPEN_FILE_AND_TYPE",
                        target=app_target,
                        param=type_content,
                        file_path=file_target,
                        confidence=0.99,
                        is_command=True,
                        raw_input=raw_input
                    )
                    self._log_result(res)
                    return res

        # 16c. Check OPEN_FILE (e.g. 'open file named "Activate.ps1"', 'open Activate.ps1 in notepad')
        open_file_patterns = [
            # open [the] file [named] "<file>" [in <app>] (supports quoted files with spaces)
            rf"{POLITE_CMD_PREFIX}(?:open|launch)\s+(?:the\s+)?file(?:\s+named)?\s+[\"'](?P<file>[^\"']+)[\"'](?:\s+(?:in|with)\s+(?P<app>\w+))?$",
            # open [the] file [named] <file> [in <app>]
            rf"{POLITE_CMD_PREFIX}(?:open|launch)\s+(?:the\s+)?file(?:\s+named)?\s+(?P<file>.+?)(?:\s+(?:in|with)\s+(?P<app>\w+))?$",
            # open <file.ext> [in <app>]
            rf"{POLITE_CMD_PREFIX}(?:open|launch)\s+[\"']?(?P<file>\S+\.\w{{1,5}})[\"']?(?:\s+(?:in|with)\s+(?P<app>\w+))?$",
        ]

        for p in open_file_patterns:
            m_open_file = re.match(p, case_raw, re.IGNORECASE) or re.match(p, raw_input, re.IGNORECASE) or re.match(p, polite_raw, re.IGNORECASE) or re.match(p, lower_raw, re.IGNORECASE)
            if m_open_file:
                gd = m_open_file.groupdict()
                file_target = gd["file"].strip().strip("\"'").strip()
                app_target = gd.get("app") or "notepad"
                if file_target and not file_target.lower().endswith((".com", ".org", ".io", ".net", ".html")):
                    res = IntentResult(
                        intent="OPEN_FILE",
                        target=app_target,
                        file_path=file_target,
                        confidence=0.98,
                        is_command=True,
                        raw_input=raw_input
                    )
                    self._log_result(res)
                    return res

        # 17. Check OPEN_APP_AND_TYPE (e.g. 'open notepad and type "notepad check true"', 'write on new notepad file hello')
        open_type_patterns = [
            # open [new] <app> [file] and type/write <text>
            r"^(?:(?:can|could|would|will)\s+you\s+(?:please\s+)?|(?:please|kindly|hey\s+echo|echo)\s+)?(?:open|launch|start|run)\s+(?:a\s+)?(?:new\s+)?(?P<app>.+?)(?:\s+file)?\s+(?:and\s+)?(?:type|write)\s+[\"']?(?P<text>.+?)[\"']?$",
            # write/type <text> in/on/into [a] [new] <app> [file]
            r"^(?:(?:can|could|would|will)\s+you\s+(?:please\s+)?|(?:please|kindly|hey\s+echo|echo)\s+)?(?:type|write)\s+[\"']?(?P<text>.+?)[\"']?\s+(?:in|on|into)\s+(?:a\s+)?(?:new\s+)?(?P<app>.+?)(?:\s+file)?$",
            # write/type in/on/into [a] [new] <app> [file] <text>
            r"^(?:(?:can|could|would|will)\s+you\s+(?:please\s+)?|(?:please|kindly|hey\s+echo|echo)\s+)?(?:type|write)\s+(?:in|on|into)\s+(?:a\s+)?(?:new\s+)?(?P<app>\w+)(?:\s+file)?(?:\s+(?:saying|with|text))?\s+[\"']?(?P<text>.+?)[\"']?$",
        ]

        for p in open_type_patterns:
            m_open_type = re.match(p, lower_raw, re.IGNORECASE) or re.match(p, polite_raw, re.IGNORECASE)
            if m_open_type:
                app_target = m_open_type.group("app").strip()
                type_content = m_open_type.group("text").strip().strip("\"'").strip()
                if app_target and type_content:
                    res = IntentResult(
                        intent="OPEN_APP_AND_TYPE",
                        target=app_target,
                        param=type_content,
                        confidence=0.98,
                        is_command=True,
                        raw_input=raw_input
                    )
                    self._log_result(res)
                    return res

        # 18. Check TYPE_TEXT (e.g. 'type "hello world"')
        type_pat = r"^(?:(?:can|could|would|will)\s+you\s+(?:please\s+)?|(?:please|kindly|hey\s+echo|echo)\s+)?(?:type|write)\s+[\"']?(?P<text>.+?)[\"']?$"
        m_type = re.match(type_pat, lower_raw, re.IGNORECASE) or re.match(type_pat, polite_raw, re.IGNORECASE)
        if m_type:
            type_content = m_type.group("text").strip().strip("\"'").strip()
            if type_content and not type_content.lower().startswith("of ") and type_content.lower() not in ("of", "a", "the", "something"):
                res = IntentResult(
                    intent="TYPE_TEXT",
                    target=None,
                    param=type_content,
                    confidence=0.95,
                    is_command=True,
                    raw_input=raw_input
                )
                self._log_result(res)
                return res

        # 19. Check CLOSE_APP & OPEN_APP
        close_verbs = ("close", "quit", "exit", "terminate", "stop", "kill")
        for verb in close_verbs:
            if normalized.startswith(f"{verb} "):
                target_app = normalized[len(verb):].strip()
                target_app = re.sub(r"^(?:the\s+|a\s+|an\s+)", "", target_app)
                target_app = re.sub(r"\s+(?:app|application)$", "", target_app).strip()
                if target_app:
                    res = IntentResult(intent="CLOSE_APP", target=target_app, confidence=0.96, is_command=True, raw_input=raw_input)
                    self._log_result(res)
                    return res

        open_verbs = ("open", "launch", "start", "run", "use")
        for verb in open_verbs:
            if normalized.startswith(f"{verb} "):
                target_app = normalized[len(verb):].strip()
                target_app = re.sub(r"^(?:the\s+|a\s+|an\s+)", "", target_app)
                target_app = re.sub(r"\s+(?:app|application)$", "", target_app).strip()
                if target_app:
                    res = IntentResult(intent="OPEN_APP", target=target_app, confidence=0.98, is_command=True, raw_input=raw_input)
                    self._log_result(res)
                    return res

        if len(normalized.split()) == 1 and len(normalized) > 2:
            res = IntentResult(intent="OPEN_APP", target=normalized, confidence=0.75, is_command=True, raw_input=raw_input)
            self._log_result(res)
            return res

        res = IntentResult(intent="AI_CHAT", confidence=0.30, is_command=False, raw_input=raw_input)
        self._log_result(res)
        return res
