from typing import Optional
from command_parser import IntentResult
from system_controller import SystemInfo, VolumeController, BrightnessController, NetworkController, DeviceController, ScreenController, RecycleBinController, PowerController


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
    return None
