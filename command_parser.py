import re
from dataclasses import dataclass
from typing import Optional


@dataclass
class IntentResult:
    intent: Optional[str] = None
    target: Optional[str] = None
    param: Optional[str] = None
    file_path: Optional[str] = None
    contact: Optional[str] = None
    message: Optional[str] = None
    application: Optional[str] = None
    liked_songs: bool = False
    confidence: float = 0.0
    is_command: bool = False
    raw_input: str = ""


def strip_polite_prefix(text: str) -> str:
    return re.sub(r"^(?:(?:can|could|would|will)\s+you\s+(?:please\s+)?|(?:please|kindly|hey\s+echo|echo)\s+)+", "", text.strip(), flags=re.I)


class TextNormalizer:
    @staticmethod
    def normalize(text: str) -> str:
        t = strip_polite_prefix(text.lower().strip())
        return re.sub(r"\s+", " ", t).strip()


class CommandParser:
    def parse(self, raw_input: str) -> IntentResult:
        if not raw_input or not raw_input.strip():
            return IntentResult(raw_input=raw_input)
        norm = TextNormalizer.normalize(raw_input)
        if "battery" in norm:
            return IntentResult(intent="GET_BATTERY", confidence=0.95, is_command=True, raw_input=raw_input)
        if "cpu" in norm:
            return IntentResult(intent="GET_CPU", confidence=0.95, is_command=True, raw_input=raw_input)
        if "ram" in norm or "memory" in norm:
            return IntentResult(intent="GET_RAM", confidence=0.95, is_command=True, raw_input=raw_input)
        if "disk" in norm or "storage" in norm:
            return IntentResult(intent="GET_DISK", confidence=0.95, is_command=True, raw_input=raw_input)
        if "gpu" in norm or "graphics" in norm:
            return IntentResult(intent="GET_GPU", confidence=0.95, is_command=True, raw_input=raw_input)
        if "wifi name" in norm or "which wifi" in norm:
            return IntentResult(intent="GET_WIFI_STATUS", confidence=0.95, is_command=True, raw_input=raw_input)
        if "ip address" in norm:
            return IntentResult(intent="GET_IP", confidence=0.95, is_command=True, raw_input=raw_input)
        if "mute" in norm and "unmute" not in norm:
            return IntentResult(intent="MUTE_VOLUME", confidence=0.95, is_command=True, raw_input=raw_input)
        if "unmute" in norm:
            return IntentResult(intent="UNMUTE_VOLUME", confidence=0.95, is_command=True, raw_input=raw_input)
        m_vol = re.search(r"volume\s+(?:to\s+)?(\d+)", norm)
        if m_vol:
            return IntentResult(intent="SET_VOLUME", param=m_vol.group(1), confidence=0.95, is_command=True, raw_input=raw_input)
        if "volume up" in norm or "increase volume" in norm:
            return IntentResult(intent="VOLUME_UP", confidence=0.95, is_command=True, raw_input=raw_input)
        if "volume down" in norm or "decrease volume" in norm:
            return IntentResult(intent="VOLUME_DOWN", confidence=0.95, is_command=True, raw_input=raw_input)
        if "current brightness" in norm or "check brightness" in norm or norm == "brightness":
            return IntentResult(intent="GET_BRIGHTNESS", confidence=0.95, is_command=True, raw_input=raw_input)
        m_bri = re.search(r"brightness\s+(?:to\s+)?(\d+)", norm)
        if m_bri:
            return IntentResult(intent="SET_BRIGHTNESS", param=m_bri.group(1), confidence=0.95, is_command=True, raw_input=raw_input)
        if "increase brightness" in norm:
            return IntentResult(intent="INCREASE_BRIGHTNESS", confidence=0.95, is_command=True, raw_input=raw_input)
        if "decrease brightness" in norm:
            return IntentResult(intent="DECREASE_BRIGHTNESS", confidence=0.95, is_command=True, raw_input=raw_input)
        if "turn on wifi" in norm or "enable wifi" in norm:
            return IntentResult(intent="ENABLE_WIFI", confidence=0.95, is_command=True, raw_input=raw_input)
        if "turn off wifi" in norm or "disable wifi" in norm:
            return IntentResult(intent="DISABLE_WIFI", confidence=0.95, is_command=True, raw_input=raw_input)
        if "turn on hotspot" in norm or "enable hotspot" in norm:
            return IntentResult(intent="ENABLE_HOTSPOT", confidence=0.95, is_command=True, raw_input=raw_input)
        if "turn off hotspot" in norm or "disable hotspot" in norm:
            return IntentResult(intent="DISABLE_HOTSPOT", confidence=0.95, is_command=True, raw_input=raw_input)
        if "airplane mode" in norm:
            return IntentResult(intent="ENABLE_AIRPLANE_MODE", confidence=0.95, is_command=True, raw_input=raw_input)
        if "turn on bluetooth" in norm or "enable bluetooth" in norm:
            return IntentResult(intent="ENABLE_BLUETOOTH", confidence=0.95, is_command=True, raw_input=raw_input)
        if "turn off bluetooth" in norm or "disable bluetooth" in norm:
            return IntentResult(intent="DISABLE_BLUETOOTH", confidence=0.95, is_command=True, raw_input=raw_input)
        if "bluetooth" in norm:
            return IntentResult(intent="GET_BLUETOOTH_STATUS", confidence=0.95, is_command=True, raw_input=raw_input)
        if "open screenshot" in norm:
            return IntentResult(intent="OPEN_SCREENSHOT_FOLDER", confidence=0.95, is_command=True, raw_input=raw_input)
        if "screenshot" in norm:
            return IntentResult(intent="TAKE_SCREENSHOT", confidence=0.95, is_command=True, raw_input=raw_input)
        if "lock pc" in norm or "lock computer" in norm:
            return IntentResult(intent="LOCK_PC", confidence=0.95, is_command=True, raw_input=raw_input)
        if "sleep pc" in norm or "sleep computer" in norm:
            return IntentResult(intent="SLEEP_PC", confidence=0.95, is_command=True, raw_input=raw_input)
        if "cancel shutdown" in norm:
            return IntentResult(intent="CANCEL_SHUTDOWN", confidence=0.95, is_command=True, raw_input=raw_input)
        if "sign out" in norm:
            return IntentResult(intent="SIGN_OUT", confidence=0.95, is_command=True, raw_input=raw_input)
        if "empty recycle bin" in norm:
            return IntentResult(intent="EMPTY_RECYCLE_BIN", confidence=0.95, is_command=True, raw_input=raw_input)
        if "shutdown" in norm:
            return IntentResult(intent="SHUTDOWN_PC", confidence=0.95, is_command=True, raw_input=raw_input)
        if "restart" in norm:
            return IntentResult(intent="RESTART_PC", confidence=0.95, is_command=True, raw_input=raw_input)
        if "hibernate" in norm:
            return IntentResult(intent="HIBERNATE_PC", confidence=0.95, is_command=True, raw_input=raw_input)
        m_min = re.search(r"^minimize\s+(.+)$", norm)
        if m_min and norm != "minimize all":
            return IntentResult(intent="MINIMIZE_APP", target=m_min.group(1), confidence=0.94, is_command=True, raw_input=raw_input)
        m_max = re.search(r"^maximize\s+(.+)$", norm)
        if m_max:
            return IntentResult(intent="MAXIMIZE_APP", target=m_max.group(1), confidence=0.94, is_command=True, raw_input=raw_input)
        m_res = re.search(r"^restore\s+(.+)$", norm)
        if m_res:
            return IntentResult(intent="RESTORE_APP", target=m_res.group(1), confidence=0.94, is_command=True, raw_input=raw_input)
        m_sw = re.search(r"^(?:switch to|bring|focus)\s+(.+)$", norm)
        if m_sw:
            return IntentResult(intent="BRING_TO_FRONT", target=m_sw.group(1), confidence=0.93, is_command=True, raw_input=raw_input)
        if norm in ("minimize all", "minimize all windows"):
            return IntentResult(intent="MINIMIZE_ALL", confidence=0.95, is_command=True, raw_input=raw_input)
        if norm in ("show desktop", "desktop"):
            return IntentResult(intent="SHOW_DESKTOP", confidence=0.95, is_command=True, raw_input=raw_input)
        if norm in ("cascade windows", "cascade"):
            return IntentResult(intent="CASCADE", confidence=0.95, is_command=True, raw_input=raw_input)
        if norm in ("tile windows", "tile"):
            return IntentResult(intent="TILE", confidence=0.95, is_command=True, raw_input=raw_input)
        if "list apps" in norm or "installed apps" in norm:
            return IntentResult(intent="LIST_APPS", confidence=0.95, is_command=True, raw_input=raw_input)
        if norm.startswith("restart "):
            return IntentResult(intent="RESTART_APP", target=norm[8:].strip(), confidence=0.95, is_command=True, raw_input=raw_input)
        if norm.startswith("close "):
            return IntentResult(intent="CLOSE_APP", target=norm[6:].strip(), confidence=0.96, is_command=True, raw_input=raw_input)
        if norm.startswith("open "):
            return IntentResult(intent="OPEN_APP", target=norm[5:].strip(), confidence=0.98, is_command=True, raw_input=raw_input)
        if norm in {"hello", "hi", "hey", "good morning", "how are you", "hello echo", "hi echo"}:
            return IntentResult(intent="AI_CHAT", confidence=1.0, is_command=False, raw_input=raw_input)
        if ".com" in norm or ".org" in norm or "http" in norm:
            m_url = re.search(r"(https?://\S+|\b\w+\.(?:com|org|io|net)\b)", norm)
            if m_url:
                return IntentResult(intent="OPEN_WEBSITE", target=m_url.group(1), confidence=0.94, is_command=True, raw_input=raw_input)
        m_cf = re.search(r"(?:create|make)\s+(?:a\s+)?(?:folder|directory)\s+(?:named\s+)?(.+)$", norm)
        if m_cf:
            return IntentResult(intent="FILE_CREATE_FOLDER", target=m_cf.group(1).strip(), confidence=0.94, is_command=True, raw_input=raw_input)
        m_df = re.search(r"delete\s+(?:the\s+)?file\s+(.+)$", norm)
        if m_df:
            return IntentResult(intent="FILE_DELETE", target=m_df.group(1).strip(), confidence=0.94, is_command=True, raw_input=raw_input)
        m_wa = re.search(r"send\s+(.+?)\s+to\s+(.+?)\s+(?:on|in)\s+(whatsapp(?:\s+beta)?)$", norm)
        if m_wa:
            return IntentResult(intent="WHATSAPP_SEND_MESSAGE", message=m_wa.group(1), contact=m_wa.group(2), application=m_wa.group(3), confidence=0.96, is_command=True, raw_input=raw_input)
        m_wc = re.search(r"open\s+(whatsapp(?:\s+beta)?)\s+(?:and\s+)?(?:open|go to)\s+(.+?)(?:\s+chat)?$", norm)
        if m_wc:
            return IntentResult(intent="WHATSAPP_OPEN_CHAT", param=m_wc.group(2), application=m_wc.group(1), confidence=0.96, is_command=True, raw_input=raw_input)
        m_vc = re.search(r"video\s+call\s+(.+?)(?:\s+on\s+(whatsapp(?:\s+beta)?))?$", norm)
        if m_vc:
            return IntentResult(intent="WHATSAPP_VIDEO_CALL", contact=m_vc.group(1), application=m_vc.group(2) or "whatsapp", confidence=0.96, is_command=True, raw_input=raw_input)
        m_ac = re.search(r"(?:voice\s+call|call)\s+(.+?)(?:\s+on\s+(whatsapp(?:\s+beta)?))?$", norm)
        if m_ac:
            return IntentResult(intent="WHATSAPP_VOICE_CALL", contact=m_ac.group(1), application=m_ac.group(2) or "whatsapp", confidence=0.96, is_command=True, raw_input=raw_input)
        return IntentResult(intent="AI_CHAT", confidence=0.3, is_command=False, raw_input=raw_input)
