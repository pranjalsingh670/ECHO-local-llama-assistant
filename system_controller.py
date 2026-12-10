import ctypes
import logging

logger = logging.getLogger("ECHO.SystemController")


class SystemInfo:
    """Retrieves real-time system metrics and hardware status."""

    @staticmethod
    def get_battery_info() -> str:
        class SYSTEM_POWER_STATUS(ctypes.Structure):
            _fields_ = [
                ("ACLineStatus", ctypes.c_byte),
                ("BatteryFlag", ctypes.c_byte),
                ("BatteryLifePercent", ctypes.c_byte),
                ("SystemStatusFlag", ctypes.c_byte),
                ("BatteryLifeTime", ctypes.c_ulong),
                ("BatteryFullLifeTime", ctypes.c_ulong),
            ]
        status = SYSTEM_POWER_STATUS()
        if ctypes.windll.kernel32.GetSystemPowerStatus(ctypes.byref(status)):
            percent = status.BatteryLifePercent
            if percent == 255:
                return "Battery status is unknown."
            charging = "Charging" if status.ACLineStatus == 1 else "Discharging"
            return f"Battery level is {percent}% ({charging})."
        return "Unable to retrieve battery status."
