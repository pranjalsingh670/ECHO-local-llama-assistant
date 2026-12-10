import ctypes
import logging
import subprocess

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

    @staticmethod
    def get_cpu_usage() -> str:
        try:
            cmd = "Get-CimInstance -ClassName Win32_Processor | Select-Object -ExpandProperty LoadPercentage"
            res = subprocess.run(["powershell", "-Command", cmd], capture_output=True, text=True, timeout=5)
            if res.returncode == 0 and res.stdout.strip():
                return f"Current CPU usage is {res.stdout.strip()}%."
        except Exception as e:
            logger.error(f"CPU query failed: {e}")
        return "Unable to retrieve CPU usage."
