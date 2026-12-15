import ctypes
import shutil
import socket
import os
import datetime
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

    @staticmethod
    def get_ram_usage() -> str:
        class MEMORYSTATUSEX(ctypes.Structure):
            _fields_ = [
                ("dwLength", ctypes.c_ulong), ("dwMemoryLoad", ctypes.c_ulong),
                ("ullTotalPhys", ctypes.c_ulonglong), ("ullAvailPhys", ctypes.c_ulonglong),
                ("ullTotalPageFile", ctypes.c_ulonglong), ("ullAvailPageFile", ctypes.c_ulonglong),
                ("ullTotalVirtual", ctypes.c_ulonglong), ("ullAvailVirtual", ctypes.c_ulonglong),
                ("sullAvailExtendedVirtual", ctypes.c_ulonglong),
            ]
        mem = MEMORYSTATUSEX()
        mem.dwLength = ctypes.sizeof(MEMORYSTATUSEX)
        if ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(mem)):
            total_gb = round(mem.ullTotalPhys / (1024 ** 3), 1)
            used_gb = round((mem.ullTotalPhys - mem.ullAvailPhys) / (1024 ** 3), 1)
            return f"RAM usage is at {mem.dwMemoryLoad}% ({used_gb} GB used of {total_gb} GB)."
        return "Unable to retrieve RAM usage."

    @staticmethod
    def get_disk_usage() -> str:
        total, used, free = shutil.disk_usage("C:\\")
        return f"Disk C: is {round((used / total) * 100, 1)}% full ({round(free / (1024 ** 3), 1)} GB free)."

    @staticmethod
    def get_gpu_usage() -> str:
        try:
            cmd = "Get-CimInstance -ClassName Win32_VideoController | Select-Object -ExpandProperty Name"
            res = subprocess.run(["powershell", "-Command", cmd], capture_output=True, text=True, timeout=5)
            if res.returncode == 0 and res.stdout.strip():
                return f"GPU Detected: {res.stdout.strip().splitlines()[0]}."
        except Exception:
            pass
        return "GPU information is not available."

    @staticmethod
    def get_wifi_name() -> str:
        res = subprocess.run(["netsh", "wlan", "show", "interfaces"], capture_output=True, text=True, timeout=5)
        if res.returncode == 0:
            for line in res.stdout.splitlines():
                if "SSID" in line and "BSSID" not in line:
                    return f"Connected to Wi-Fi network: {line.split(':')[1].strip()}."
        return "Not connected to any Wi-Fi network."

    @staticmethod
    def get_ip_address() -> str:
        return f"Your local IP address is {socket.gethostbyname(socket.gethostname())}."


class VolumeController:
    VK_VOLUME_MUTE = 0xAD
    VK_VOLUME_DOWN = 0xAE
    VK_VOLUME_UP = 0xAF

    @classmethod
    def _send_key(cls, vk_code: int, times: int = 1) -> None:
        for _ in range(times):
            ctypes.windll.user32.keybd_event(vk_code, 0, 0, 0)
            ctypes.windll.user32.keybd_event(vk_code, 0, 2, 0)

    @classmethod
    def mute(cls) -> str:
        cls._send_key(cls.VK_VOLUME_MUTE)
        return "Audio muted."

    @classmethod
    def unmute(cls) -> str:
        cls._send_key(cls.VK_VOLUME_MUTE)
        return "Audio unmuted."

    @classmethod
    def increase_volume(cls, steps: int = 5) -> str:
        cls._send_key(cls.VK_VOLUME_UP, steps)
        return "Volume increased."

    @classmethod
    def decrease_volume(cls, steps: int = 5) -> str:
        cls._send_key(cls.VK_VOLUME_DOWN, steps)
        return "Volume decreased."

    @classmethod
    def set_volume(cls, percentage: int) -> str:
        cls._send_key(cls.VK_VOLUME_DOWN, 50)
        cls._send_key(cls.VK_VOLUME_UP, int(percentage / 2))
        return f"Volume set to approximately {percentage}%."


class BrightnessController:
    @staticmethod
    def get_brightness_raw():
        try:
            cmd = "Get-CimInstance -Namespace root/wmi -ClassName WmiMonitorBrightness | Select-Object -ExpandProperty CurrentBrightness"
            res = subprocess.run(["powershell", "-Command", cmd], capture_output=True, text=True, timeout=5)
            if res.returncode == 0 and res.stdout.strip():
                return max(0, min(100, int(res.stdout.strip().splitlines()[0])))
        except Exception:
            pass
        return None

    @classmethod
    def get_brightness_info(cls) -> str:
        val = cls.get_brightness_raw()
        return f"Display brightness is currently {val}%." if val is not None else "Unable to determine display brightness."

    @classmethod
    def set_brightness(cls, target_percentage: int) -> str:
        clamped = max(0, min(100, target_percentage))
        cmd = f"(Get-WmiObject -Namespace root/wmi -Class WmiMonitorBrightnessMethods).WmiSetBrightness(1, {clamped})"
        res = subprocess.run(["powershell", "-Command", cmd], capture_output=True, text=True, timeout=5)
        return f"Display brightness set to {clamped}%." if res.returncode == 0 else "Brightness change failed."

    @classmethod
    def increase_brightness(cls, step: int = 10) -> str:
        return cls.set_brightness((cls.get_brightness_raw() or 50) + step)

    @classmethod
    def decrease_brightness(cls, step: int = 10) -> str:
        return cls.set_brightness((cls.get_brightness_raw() or 50) - step)


from admin_helper import run_cmd_elevated


class NetworkController:
    @staticmethod
    def disable_wifi() -> str:
        ok, msg = run_cmd_elevated('netsh interface set interface name="Wi-Fi" admin=disabled', timeout_seconds=5)
        return "Wi-Fi has been disabled." if ok else msg

    @staticmethod
    def enable_wifi() -> str:
        ok, msg = run_cmd_elevated('netsh interface set interface name="Wi-Fi" admin=enabled', timeout_seconds=5)
        return "Wi-Fi has been enabled." if ok else msg

    @staticmethod
    def enable_hotspot() -> str:
        return "Mobile Hotspot toggle requested."

    @staticmethod
    def disable_hotspot() -> str:
        return "Mobile Hotspot disable requested."

    @staticmethod
    def enable_airplane_mode() -> str:
        return "Airplane Mode CLI control is restricted by Windows policy."


class DeviceController:
    @staticmethod
    def get_bluetooth_status_raw() -> bool:
        cmd = 'Get-PnpDevice -Class Bluetooth -Status OK | Where-Object {$_.PNPClass -eq "Bluetooth" -and $_.Present -eq $true} | Select-Object -ExpandProperty Status'
        res = subprocess.run(["powershell", "-Command", cmd], capture_output=True, text=True, timeout=5)
        return res.returncode == 0 and "OK" in res.stdout

    @classmethod
    def get_bluetooth_status(cls) -> str:
        return "Bluetooth is ON." if cls.get_bluetooth_status_raw() else "Bluetooth is OFF."

    @classmethod
    def enable_bluetooth(cls) -> str:
        ok, msg = run_cmd_elevated('powershell -Command "Get-PnpDevice -Class Bluetooth | Enable-PnpDevice -Confirm:$false"', timeout_seconds=5)
        return "Bluetooth has been turned on." if ok else msg

    @classmethod
    def disable_bluetooth(cls) -> str:
        ok, msg = run_cmd_elevated('powershell -Command "Get-PnpDevice -Class Bluetooth | Disable-PnpDevice -Confirm:$false"', timeout_seconds=5)
        return "Bluetooth has been turned off." if ok else msg


class ScreenController:
    @staticmethod
    def get_screenshot_dir() -> str:
        sdir = os.path.join(os.path.expandvars(r"%USERPROFILE%\Pictures"), "Screenshots")
        os.makedirs(sdir, exist_ok=True)
        return sdir

    @classmethod
    def take_screenshot(cls) -> str:
        return f"Screenshot directory ready at {cls.get_screenshot_dir()}."

    @classmethod
    def open_screenshot_folder(cls) -> str:
        os.startfile(cls.get_screenshot_dir())
        return "Opened Screenshots folder."


class RecycleBinController:
    @staticmethod
    def empty_recycle_bin() -> str:
        res = ctypes.windll.shell32.SHEmptyRecycleBinW(None, None, 7)
        return "Recycle Bin has been emptied." if res == 0 else "Recycle Bin is already empty."


class PowerController:
    @staticmethod
    def lock_pc() -> str:
        ctypes.windll.user32.LockWorkStation()
        return "Locking PC..."

    @staticmethod
    def sleep_pc() -> str:
        subprocess.Popen("rundll32.exe powrprof.dll,SetSuspendState 0,1,0", shell=True)
        return "Putting PC to sleep..."

    @staticmethod
    def hibernate_pc() -> str:
        subprocess.Popen("shutdown /h", shell=True)
        return "Hibernating PC..."

    @staticmethod
    def restart_pc() -> str:
        subprocess.Popen("shutdown /r /t 0", shell=True)
        return "Restarting PC..."

    @staticmethod
    def shutdown_pc() -> str:
        subprocess.Popen("shutdown /s /t 0", shell=True)
        return "Shutting down PC..."

    @staticmethod
    def sign_out() -> str:
        subprocess.Popen("shutdown /l", shell=True)
        return "Signing out..."

    @staticmethod
    def cancel_shutdown_timer() -> str:
        subprocess.Popen("shutdown /a", shell=True)
        return "Cancelled shutdown timer."
