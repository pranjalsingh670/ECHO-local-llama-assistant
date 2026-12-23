from typing import Optional
import os
import subprocess
import time
import webbrowser
from app_discovery import AppDiscovery, AppInfo
from command_parser import IntentResult

_app_discovery: Optional[AppDiscovery] = None


def initialize_app_discovery() -> AppDiscovery:
    global _app_discovery
    if _app_discovery is None:
        _app_discovery = AppDiscovery()
    return _app_discovery


def open_app_target(info: AppInfo) -> str:
    os.startfile(info.target_path)
    return f"Opening {info.display_name}..."


def close_app_target(info: AppInfo) -> str:
    for proc in info.process_names:
        subprocess.run(["taskkill", "/IM", proc, "/F"], capture_output=True)
    return f"{info.display_name} has been closed."
from window_controller import WindowController
from system_controller import SystemInfo, VolumeController, BrightnessController, NetworkController, DeviceController, ScreenController, RecycleBinController, PowerController


DANGEROUS_INTENTS = {
    "SHUTDOWN_PC": ("shutdown your computer", PowerController.shutdown_pc),
    "RESTART_PC": ("restart your computer", PowerController.restart_pc),
    "HIBERNATE_PC": ("hibernate your computer", PowerController.hibernate_pc),
    "EMPTY_RECYCLE_BIN": ("empty the Recycle Bin", RecycleBinController.empty_recycle_bin),
}


class ConfirmationEngine:
    pending_intent: Optional[str] = None
    pending_label: Optional[str] = None

    @classmethod
    def request_confirmation(cls, intent: str, label: str) -> str:
        if intent in DANGEROUS_INTENTS:
            cls.pending_intent = intent
            cls.pending_label = label
            return f"Are you sure you want to {label}? (yes/no)"
        return label

    @classmethod
    def handle_response(cls, response: str) -> Optional[str]:
        if not cls.pending_intent or cls.pending_intent not in DANGEROUS_INTENTS:
            return None
        clean = response.lower().strip()
        intent = cls.pending_intent
        cls.pending_intent = None
        cls.pending_label = None
        if clean in ("yes", "y", "confirm", "sure"):
            _, func = DANGEROUS_INTENTS[intent]
            return func()
        if clean in ("no", "n", "cancel"):
            return "Action cancelled."
        return None


def execute_desktop_command(parsed: IntentResult) -> Optional[str]:
    if not parsed or not parsed.is_command:
        return None
    intent = parsed.intent
    if intent == "GET_BATTERY":
        return SystemInfo.get_battery_info()

    if intent == "GET_CPU":
        return SystemInfo.get_cpu_usage()
    if intent == "GET_RAM":
        return SystemInfo.get_ram_usage()
    if intent == "GET_DISK":
        return SystemInfo.get_disk_usage()
    if intent == "GET_GPU":
        return SystemInfo.get_gpu_usage()
    if intent == "GET_WIFI_STATUS":
        return SystemInfo.get_wifi_name()
    if intent == "GET_IP":
        return SystemInfo.get_ip_address()
    if intent == "MUTE_VOLUME":
        return VolumeController.mute()
    if intent == "UNMUTE_VOLUME":
        return VolumeController.unmute()
    if intent == "VOLUME_UP":
        return VolumeController.increase_volume()
    if intent == "VOLUME_DOWN":
        return VolumeController.decrease_volume()
    if intent == "SET_VOLUME" and parsed.param:
        return VolumeController.set_volume(int(parsed.param))
    if intent == "GET_BRIGHTNESS":
        return BrightnessController.get_brightness_info()
    if intent == "SET_BRIGHTNESS" and parsed.param:
        return BrightnessController.set_brightness(int(parsed.param))
    if intent == "INCREASE_BRIGHTNESS":
        return BrightnessController.increase_brightness()
    if intent == "DECREASE_BRIGHTNESS":
        return BrightnessController.decrease_brightness()
    if intent == "ENABLE_WIFI":
        return NetworkController.enable_wifi()
    if intent == "DISABLE_WIFI":
        return NetworkController.disable_wifi()
    if intent == "ENABLE_HOTSPOT":
        return NetworkController.enable_hotspot()
    if intent == "DISABLE_HOTSPOT":
        return NetworkController.disable_hotspot()
    if intent == "ENABLE_AIRPLANE_MODE":
        return NetworkController.enable_airplane_mode()
    if intent == "ENABLE_BLUETOOTH":
        return DeviceController.enable_bluetooth()
    if intent == "DISABLE_BLUETOOTH":
        return DeviceController.disable_bluetooth()
    if intent == "GET_BLUETOOTH_STATUS":
        return DeviceController.get_bluetooth_status()
    if intent == "TAKE_SCREENSHOT":
        return ScreenController.take_screenshot()
    if intent == "OPEN_SCREENSHOT_FOLDER":
        return ScreenController.open_screenshot_folder()
    if intent == "LOCK_PC":
        return PowerController.lock_pc()
    if intent == "SLEEP_PC":
        return PowerController.sleep_pc()
    if intent == "SIGN_OUT":
        return PowerController.sign_out()
    if intent == "CANCEL_SHUTDOWN":
        return PowerController.cancel_shutdown_timer()
    if intent in DANGEROUS_INTENTS:
        label, _ = DANGEROUS_INTENTS[intent]
        return ConfirmationEngine.request_confirmation(intent, label)
    if intent == "MINIMIZE_APP" and parsed.target:
        return WindowController.minimize_app(parsed.target)
    if intent == "MAXIMIZE_APP" and parsed.target:
        return WindowController.maximize_app(parsed.target)
    if intent == "RESTORE_APP" and parsed.target:
        return WindowController.restore_app(parsed.target)
    if intent == "BRING_TO_FRONT" and parsed.target:
        return WindowController.bring_to_front(parsed.target)
    if intent == "MINIMIZE_ALL":
        return WindowController.minimize_all_windows()
    if intent == "SHOW_DESKTOP":
        return WindowController.show_desktop()
    if intent == "CASCADE":
        return WindowController.cascade_windows()
    if intent == "TILE":
        return WindowController.tile_windows()
    if intent == "LIST_APPS":
        apps = initialize_app_discovery().list_all_apps()
        return f"Discovered Applications ({len(apps)}):\n" + "\n".join(f" - {a}" for a in apps)
    if intent in ("OPEN_APP", "OPEN") and parsed.target:
        info = initialize_app_discovery().find_app(parsed.target)
        return open_app_target(info) if info else "I couldn't find that application."
    if intent in ("CLOSE_APP", "CLOSE") and parsed.target:
        info = initialize_app_discovery().find_app(parsed.target)
        return close_app_target(info) if info else "I couldn't find that application."
    if intent == "RESTART_APP" and parsed.target:
        info = initialize_app_discovery().find_app(parsed.target)
        if not info:
            return "I couldn't find that application."
        close_app_target(info)
        time.sleep(1)
        return open_app_target(info)
    if intent == "OPEN_WEBSITE" and parsed.target:
        url = parsed.target if parsed.target.startswith("http") else f"https://{parsed.target}"
        webbrowser.open(url)
        return f"Opening {parsed.target}..."
    if intent == "FILE_CREATE_FOLDER" and parsed.target:
        os.makedirs(parsed.target, exist_ok=True)
        return f"Folder '{parsed.target}' created successfully."
    if intent == "FILE_DELETE" and parsed.target:
        if os.path.exists(parsed.target):
            os.remove(parsed.target)
            return f"File '{parsed.target}' deleted successfully."
        return f"File '{parsed.target}' does not exist."
    if intent == "WHATSAPP_OPEN_CHAT" and parsed.param:
        app_var = parsed.application or "whatsapp"
        info = initialize_app_discovery().find_app(app_var)
        if info:
            open_app_target(info)
        return f"Opened {parsed.param}'s {app_var} chat."
    if intent == "WHATSAPP_SEND_MESSAGE" and parsed.contact and parsed.message:
        app_var = parsed.application or "whatsapp"
        return f"Message sent to {parsed.contact} on {app_var}: {parsed.message}"
    if intent in ("WHATSAPP_VIDEO_CALL", "WHATSAPP_VOICE_CALL") and parsed.contact:
        ctype = "video" if intent == "WHATSAPP_VIDEO_CALL" else "voice"
        return f"Starting {ctype} call with {parsed.contact} on {parsed.application or 'WhatsApp'}."
    return None
