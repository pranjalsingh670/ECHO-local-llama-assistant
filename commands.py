from typing import Optional
from command_parser import IntentResult
from system_controller import SystemInfo, VolumeController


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
    return None
