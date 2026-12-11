from typing import Optional
from command_parser import IntentResult
from system_controller import SystemInfo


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
    return None
