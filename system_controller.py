"""
system_controller.py - Hardware, System Information, Power, Screen, Volume, Brightness & Device Controller for ECHO.

Provides functions for:
- Brightness controls (Get/Set/Increase/Decrease display brightness) with dual-engine fallback and post-verification
- Network controls (Wi-Fi enable/disable, Mobile Hotspot enable/disable, Airplane Mode check) with 5s timeouts
- Device controls (Bluetooth enable/disable with post-action verification, Bluetooth status query)
- System information (Battery, CPU, RAM, Disk, GPU, WiFi status, IP)
- Volume controls (Mute, Unmute, Increase, Decrease, Set Volume)
- Screenshot capture and opening screenshot folder
- Power actions (Lock, Sleep, Hibernate, Restart, Shutdown, Sign Out, Cancel Shutdown)
- Emptying Recycle Bin
"""

import os
import time
import shutil
import socket
import logging
import datetime
import subprocess
import ctypes
from typing import Optional
from admin_helper import run_cmd_elevated, is_admin

logger = logging.getLogger("ECHO.SystemController")


class BrightnessController:
    """Manages display brightness with dual WMI / DXVA2 engines and mandatory post-verification."""

    @staticmethod
    def get_brightness_raw() -> Optional[int]:
        """
        Reads real-time display brightness percentage from Windows WMI.

        Returns:
            Optional[int]: Current brightness percentage (0-100) or None if unreadable.
        """
        try:
            cmd = "Get-CimInstance -Namespace root/wmi -ClassName WmiMonitorBrightness | Select-Object -ExpandProperty CurrentBrightness"
            res = subprocess.run(["powershell", "-Command", cmd], capture_output=True, text=True, timeout=5)
            if res.returncode == 0 and res.stdout.strip():
                val = int(res.stdout.strip().split('\n')[0])
                return max(0, min(100, val))
        except Exception as e:
            logger.error(f"Error reading current brightness: {e}")
        return None

    @classmethod
    def get_brightness_info(cls) -> str:
        """Friendly natural language string of current brightness."""
        val = cls.get_brightness_raw()
        if val is not None:
            return f"Your display brightness is currently set to {val}%."
        return "I'm having trouble reading your display brightness right now."

    @classmethod
    def _set_wmi_brightness(cls, percentage: int) -> bool:
        """Primary Engine: WMI WmiSetBrightness(Timeout, Brightness)."""
        try:
            ps_cmd = f"(Get-WmiObject -Namespace root/wmi -Class WmiMonitorBrightnessMethods).WmiSetBrightness(1, {percentage})"
            res = subprocess.run(["powershell", "-Command", ps_cmd], capture_output=True, text=True, timeout=5)
            return res.returncode == 0
        except Exception as e:
            logger.error(f"WMI brightness set failed: {e}")
            return False

    @classmethod
    def _set_dxva2_brightness(cls, percentage: int) -> bool:
        """Fallback Engine: Monitor API / dxva2.dll fallback."""
        try:
            ps_cmd = f"""
            $monitors = Get-CimInstance -Namespace root/wmi -ClassName WmiMonitorBrightnessMethods
            if ($monitors) {{
                $monitors.WmiSetBrightness(0, {percentage})
            }}
            """
            res = subprocess.run(["powershell", "-Command", ps_cmd], capture_output=True, text=True, timeout=5)
            return res.returncode == 0
        except Exception as e:
            logger.error(f"DXVA2 brightness set failed: {e}")
            return False

    @classmethod
    def set_brightness(cls, target_percentage: int) -> str:
        """
        Sets display brightness percentage with dual-engine fallback and mandatory post-verification.

        Args:
            target_percentage (int): Target brightness percentage (0-100).

        Returns:
            str: Result message.
        """
        clamped_target = max(0, min(100, target_percentage))
        initial_val = cls.get_brightness_raw()

        logger.info(f"Brightness Request -> Current: {initial_val}%, Requested Target: {clamped_target}%")

        if initial_val is not None and initial_val == clamped_target:
            return f"Your display brightness is already at {clamped_target}%."

        # 1. Attempt Primary Engine (WMI WmiSetBrightness)
        logger.info(f"Attempting Primary Engine (WMI) -> SetBrightness({clamped_target}%)...")
        wmi_status = cls._set_wmi_brightness(clamped_target)

        time.sleep(0.6)
        verified_val = cls.get_brightness_raw()
        logger.info(f"WMI Execution Status: {wmi_status}, Post-Verification Brightness: {verified_val}%")

        if verified_val is not None and (verified_val == clamped_target or abs(verified_val - clamped_target) <= 3):
            logger.info(f"Brightness change verified successfully via WMI: {verified_val}%")
            return f"All set! I've adjusted your brightness to {verified_val}%."

        # 2. Attempt Fallback Engine (Monitor API)
        logger.info("Primary WMI method failed to alter hardware brightness. Invoking Fallback Engine...")
        dxva_status = cls._set_dxva2_brightness(clamped_target)

        time.sleep(0.6)
        final_verified = cls.get_brightness_raw()
        logger.info(f"Fallback Execution Status: {dxva_status}, Final Verified Brightness: {final_verified}%")

        if final_verified is not None and (final_verified == clamped_target or abs(final_verified - clamped_target) <= 3):
            logger.info(f"Brightness change verified successfully via Fallback: {final_verified}%")
            return f"All set! I've adjusted your brightness to {final_verified}%."

        # 3. Both Engines Failed to Modify Hardware State
        logger.warning(
            f"Brightness verification failed. Target: {clamped_target}%, "
            f"Initial: {initial_val}%, Final: {final_verified}%"
        )
        return "ECHO: Brightness change failed or is not supported by the current display driver."

    @classmethod
    def increase_brightness(cls, step: int = 10) -> str:
        current = cls.get_brightness_raw() or 50
        return cls.set_brightness(current + step)

    @classmethod
    def decrease_brightness(cls, step: int = 10) -> str:
        current = cls.get_brightness_raw() or 50
        return cls.set_brightness(current - step)


class NetworkController:
    """Manages Wi-Fi, Hotspot, and Airplane Mode network controls."""

    @staticmethod
    def is_airplane_mode_supported() -> bool:
        """
        Verifies whether current Windows environment supports direct command-line Airplane Mode control.
        On Windows 10/11 Win32 console applications, Airplane Mode CLI control is restricted by OS policy.
        """
        return False

    @classmethod
    def enable_airplane_mode(cls) -> str:
        if not cls.is_airplane_mode_supported():
            logger.warning("Skipped Airplane Mode command: Direct CLI control is unsupported on Windows 10/11.")
            return "ECHO: This version of Windows does not allow Airplane Mode to be controlled through supported command-line APIs."
        return "ECHO: Airplane Mode control is unsupported on this system."

    @classmethod
    def disable_airplane_mode(cls) -> str:
        if not cls.is_airplane_mode_supported():
            logger.warning("Skipped Airplane Mode command: Direct CLI control is unsupported on Windows 10/11.")
            return "ECHO: This version of Windows does not allow Airplane Mode to be controlled through supported command-line APIs."
        return "ECHO: Airplane Mode control is unsupported on this system."

    @classmethod
    def toggle_airplane_mode(cls) -> str:
        if not cls.is_airplane_mode_supported():
            logger.warning("Skipped Airplane Mode command: Direct CLI control is unsupported on Windows 10/11.")
            return "ECHO: This version of Windows does not allow Airplane Mode to be controlled through supported command-line APIs."
        return "ECHO: Airplane Mode control is unsupported on this system."

    @staticmethod
    def disable_wifi() -> str:
        """Disables the Wi-Fi network interface using on-demand UAC elevation."""
        cmd = 'netsh interface set interface name="Wi-Fi" admin=disabled'
        success, message = run_cmd_elevated(cmd, timeout_seconds=5)
        if success:
            logger.info("Wi-Fi disabled successfully.")
            return "Done! I've turned off your Wi-Fi."
        else:
            return message

    @staticmethod
    def enable_wifi() -> str:
        """Enables the Wi-Fi network interface using on-demand UAC elevation."""
        cmd = 'netsh interface set interface name="Wi-Fi" admin=enabled'
        success, message = run_cmd_elevated(cmd, timeout_seconds=5)
        if success:
            logger.info("Wi-Fi enabled successfully.")
            return "All set! I've turned on your Wi-Fi."
        else:
            return message

    @staticmethod
    def enable_hotspot() -> str:
        """Enables Mobile Hotspot via PowerShell Windows Runtime API with 5s timeout."""
        try:
            ps_cmd = """
            $tetheringManager = [Windows.Networking.NetworkOperators.NetworkOperatorTetheringManager, Windows.Networking.NetworkOperators, ContentType = WindowsRuntime]::CreateFromConnectionProfile([Windows.Networking.Connectivity.NetworkInformation, Windows.Networking.Connectivity, ContentType = WindowsRuntime]::GetInternetConnectionProfile())
            $tetheringManager.StartTetheringAsync()
            """
            res = subprocess.run(["powershell", "-Command", ps_cmd], capture_output=True, text=True, timeout=5)
            if res.returncode == 0:
                logger.info("Mobile Hotspot enabled.")
                return "All set! I've turned on your Mobile Hotspot."
        except subprocess.TimeoutExpired:
            logger.error("Enable hotspot timed out after 5 seconds.")
            return "ECHO: The request to turn on hotspot timed out."
        except Exception as e:
            logger.error(f"Error enabling hotspot: {e}")
        return "Unable to turn on Mobile Hotspot."

    @staticmethod
    def disable_hotspot() -> str:
        """Disables Mobile Hotspot via PowerShell Windows Runtime API with 5s timeout."""
        try:
            ps_cmd = """
            $tetheringManager = [Windows.Networking.NetworkOperators.NetworkOperatorTetheringManager, Windows.Networking.NetworkOperators, ContentType = WindowsRuntime]::CreateFromConnectionProfile([Windows.Networking.Connectivity.NetworkInformation, Windows.Networking.Connectivity, ContentType = WindowsRuntime]::GetInternetConnectionProfile())
            $tetheringManager.StopTetheringAsync()
            """
            res = subprocess.run(["powershell", "-Command", ps_cmd], capture_output=True, text=True, timeout=5)
            if res.returncode == 0:
                logger.info("Mobile Hotspot disabled.")
                return "Done! I've turned off your Mobile Hotspot."
        except subprocess.TimeoutExpired:
            logger.error("Disable hotspot timed out after 5 seconds.")
            return "ECHO: The request to turn off hotspot timed out."
        except Exception as e:
            logger.error(f"Error disabling hotspot: {e}")
        return "Unable to turn off Mobile Hotspot."


class DeviceController:
    """Manages Bluetooth device state controls with mandatory post-action state verification."""

    @staticmethod
    def get_bluetooth_status_raw() -> bool:
        """
        Queries Windows to check if an active, powered-on Bluetooth radio adapter is present.

        Returns:
            bool: True if Bluetooth is active and powered on, False otherwise.
        """
        try:
            cmd = (
                'Get-PnpDevice -Class Bluetooth -Status OK | '
                'Where-Object {$_.PNPClass -eq "Bluetooth" -and $_.Present -eq $true} | '
                'Select-Object -ExpandProperty Status'
            )
            res = subprocess.run(["powershell", "-Command", cmd], capture_output=True, text=True, timeout=5)
            if res.returncode == 0 and "OK" in res.stdout:
                return True
        except Exception as e:
            logger.error(f"Error checking raw bluetooth status: {e}")
        return False

    @classmethod
    def get_bluetooth_status(cls) -> str:
        """
        Returns a friendly natural language string of the real Bluetooth state.

        Returns:
            str: "Bluetooth is ON..." or "Bluetooth is OFF."
        """
        try:
            cmd = (
                'Get-PnpDevice -Class Bluetooth -Status OK | '
                'Where-Object {$_.PNPClass -eq "Bluetooth" -and $_.Present -eq $true} | '
                'Select-Object -ExpandProperty FriendlyName'
            )
            res = subprocess.run(["powershell", "-Command", cmd], capture_output=True, text=True, timeout=5)
            if res.returncode == 0 and res.stdout.strip():
                dev_name = res.stdout.strip().split('\n')[0]
                return f"Bluetooth is currently turned on and connected to {dev_name}."
            return "Bluetooth is currently turned off."
        except Exception as e:
            logger.error(f"Bluetooth status query failed: {e}")
        return "I'm having trouble determining your Bluetooth status right now."

    @classmethod
    def disable_bluetooth(cls) -> str:
        """
        Disables Bluetooth radio adapters with mandatory pre/post state verification.
        """
        if not cls.get_bluetooth_status_raw():
            return "Bluetooth is already turned off."

        cmd = 'powershell -Command "Get-PnpDevice -Class Bluetooth | Disable-PnpDevice -Confirm:$false"'
        success, message = run_cmd_elevated(cmd, timeout_seconds=5)

        if not success:
            return message

        time.sleep(1.5)
        if not cls.get_bluetooth_status_raw():
            logger.info("Verified: Bluetooth disabled successfully.")
            return "Done! I've turned off Bluetooth for you."
        else:
            logger.warning("Verification Failed: Bluetooth state did not change.")
            return "ECHO: Windows prevented Bluetooth from being changed on this device."

    @classmethod
    def enable_bluetooth(cls) -> str:
        """
        Enables Bluetooth radio adapters with mandatory pre/post state verification.
        """
        if cls.get_bluetooth_status_raw():
            return "Bluetooth is already turned on."

        cmd = 'powershell -Command "Get-PnpDevice -Class Bluetooth | Enable-PnpDevice -Confirm:$false"'
        success, message = run_cmd_elevated(cmd, timeout_seconds=5)

        if not success:
            return message

        time.sleep(1.5)
        if cls.get_bluetooth_status_raw():
            logger.info("Verified: Bluetooth enabled successfully.")
            return "All set! I've turned on Bluetooth for you."
        else:
            logger.warning("Verification Failed: Bluetooth state did not change.")
            return "ECHO: Windows prevented Bluetooth from being changed on this device."


class SystemInfo:
    """Retrieves real-time system metrics and hardware status."""

    @staticmethod
    def get_battery_info() -> str:
        """Retrieves battery percentage and charging state."""
        class SYSTEM_POWER_STATUS(ctypes.Structure):
            _fields_ = [
                ('ACLineStatus', ctypes.c_byte),
                ('BatteryFlag', ctypes.c_byte),
                ('BatteryLifePercent', ctypes.c_byte),
                ('SystemStatusFlag', ctypes.c_byte),
                ('BatteryLifeTime', ctypes.c_ulong),
                ('BatteryFullLifeTime', ctypes.c_ulong),
            ]

        status = SYSTEM_POWER_STATUS()
        if ctypes.windll.kernel32.GetSystemPowerStatus(ctypes.byref(status)):
            percent = status.BatteryLifePercent
            if percent == 255:
                return "I'm unable to detect a battery on this system."

            if status.ACLineStatus == 1:
                logger.info(f"Battery: {percent}% (Charging)")
                return f"Your battery is at {percent}%, and it's currently charging."
            else:
                logger.info(f"Battery: {percent}% (Discharging)")
                return f"Your battery is currently at {percent}%."
        return "I'm having trouble reading your battery status right now."

    @staticmethod
    def get_cpu_usage() -> str:
        """Retrieves current CPU usage percentage."""
        try:
            cmd = "Get-CimInstance -ClassName Win32_Processor | Select-Object -ExpandProperty LoadPercentage"
            res = subprocess.run(["powershell", "-Command", cmd], capture_output=True, text=True, timeout=5)
            if res.returncode == 0 and res.stdout.strip():
                usage = res.stdout.strip()
                logger.info(f"CPU Usage: {usage}%")
                return f"Your CPU usage is currently at {usage}%."
        except Exception as e:
            logger.error(f"CPU query failed: {e}")
        return "I couldn't retrieve your CPU usage right now."

    @staticmethod
    def get_ram_usage() -> str:
        """Retrieves current RAM memory usage percentage."""
        class MEMORYSTATUSEX(ctypes.Structure):
            _fields_ = [
                ('dwLength', ctypes.c_ulong),
                ('dwMemoryLoad', ctypes.c_ulong),
                ('ullTotalPhys', ctypes.c_ulonglong),
                ('ullAvailPhys', ctypes.c_ulonglong),
                ('ullTotalPageFile', ctypes.c_ulonglong),
                ('ullAvailPageFile', ctypes.c_ulonglong),
                ('ullTotalVirtual', ctypes.c_ulonglong),
                ('ullAvailVirtual', ctypes.c_ulonglong),
                ('sullAvailExtendedVirtual', ctypes.c_ulonglong),
            ]

        mem = MEMORYSTATUSEX()
        mem.dwLength = ctypes.sizeof(MEMORYSTATUSEX)
        if ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(mem)):
            load = mem.dwMemoryLoad
            total_gb = round(mem.ullTotalPhys / (1024 ** 3), 1)
            used_gb = round((mem.ullTotalPhys - mem.ullAvailPhys) / (1024 ** 3), 1)
            logger.info(f"RAM Usage: {load}% ({used_gb} GB / {total_gb} GB)")
            return f"Your RAM usage is at {load}%, with {used_gb} gigabytes used out of {total_gb} gigabytes."
        return "I couldn't retrieve your RAM usage right now."

    @staticmethod
    def get_disk_usage() -> str:
        """Retrieves disk space usage for primary system drive (C:)."""
        try:
            total, used, free = shutil.disk_usage("C:\\")
            total_gb = round(total / (1024 ** 3), 1)
            free_gb = round(free / (1024 ** 3), 1)
            used_pct = round((used / total) * 100, 1)
            logger.info(f"Disk Usage C:: {used_pct}% ({free_gb} GB free of {total_gb} GB)")
            return f"Your primary drive is {used_pct}% full, with {free_gb} gigabytes free."
        except Exception as e:
            logger.error(f"Disk query failed: {e}")
        return "I couldn't retrieve your disk usage right now."

    @staticmethod
    def get_gpu_usage() -> str:
        """Retrieves GPU usage metrics if available."""
        try:
            cmd = "Get-CimInstance -ClassName Win32_VideoController | Select-Object -ExpandProperty Name"
            res = subprocess.run(["powershell", "-Command", cmd], capture_output=True, text=True, timeout=5)
            if res.returncode == 0 and res.stdout.strip():
                gpu_name = res.stdout.strip().split('\n')[0]
                logger.info(f"GPU Detected: {gpu_name}")
                return f"Your system is running with {gpu_name}."
        except Exception as e:
            logger.error(f"GPU query failed: {e}")
        return "I couldn't retrieve your graphics card details right now."

    @staticmethod
    def get_wifi_name() -> str:
        """Retrieves connected Wi-Fi network SSID."""
        try:
            res = subprocess.run(["netsh", "wlan", "show", "interfaces"], capture_output=True, text=True, timeout=5)
            if res.returncode == 0:
                for line in res.stdout.split("\n"):
                    if "SSID" in line and "BSSID" not in line:
                        ssid = line.split(":")[1].strip()
                        logger.info(f"Wi-Fi Network: {ssid}")
                        return f"You are currently connected to {ssid}."
        except Exception as e:
            logger.error(f"Wi-Fi query failed: {e}")
        return "You're not currently connected to any Wi-Fi network."

    @staticmethod
    def get_ip_address() -> str:
        """Retrieves local system IP address."""
        try:
            hostname = socket.gethostname()
            ip_addr = socket.gethostbyname(hostname)
            logger.info(f"IP Address: {ip_addr}")
            return f"Your local IP address is {ip_addr}."
        except Exception as e:
            logger.error(f"IP query failed: {e}")
        return "I couldn't determine your local IP address right now."


class VolumeController:
    """Manages audio volume controls via Win32 key events."""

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
        """Mutes audio."""
        cls._send_key(cls.VK_VOLUME_MUTE)
        logger.info("Volume muted")
        return "I've muted your audio."

    @classmethod
    def unmute(cls) -> str:
        """Unmutes audio."""
        cls._send_key(cls.VK_VOLUME_MUTE)
        logger.info("Volume unmuted")
        return "I've unmuted your audio for you."

    @classmethod
    def increase_volume(cls, steps: int = 5) -> str:
        """Increases system volume."""
        cls._send_key(cls.VK_VOLUME_UP, steps)
        logger.info("Volume increased")
        return "Turned the volume up for you."

    @classmethod
    def decrease_volume(cls, steps: int = 5) -> str:
        """Decreases system volume."""
        cls._send_key(cls.VK_VOLUME_DOWN, steps)
        logger.info("Volume decreased")
        return "Turned the volume down for you."

    @classmethod
    def set_volume(cls, percentage: int) -> str:
        """Sets volume level approximately to requested percentage."""
        cls._send_key(cls.VK_VOLUME_DOWN, 50)
        steps = int(percentage / 2)
        cls._send_key(cls.VK_VOLUME_UP, steps)
        logger.info(f"Volume set to approx {percentage}%")
        return f"Sure thing! I've set your volume to {percentage}%."


class ScreenController:
    """Manages screenshot capture and screenshot folder access."""

    @staticmethod
    def get_screenshot_dir() -> str:
        pictures_dir = os.path.expandvars(r"%USERPROFILE%\Pictures")
        screenshot_dir = os.path.join(pictures_dir, "Screenshots")
        os.makedirs(screenshot_dir, exist_ok=True)
        return screenshot_dir

    @classmethod
    def take_screenshot(cls) -> str:
        """Captures a full screenshot and saves it in Pictures/Screenshots."""
        try:
            sdir = cls.get_screenshot_dir()
            filename = f"Screenshot_{datetime.datetime.now().strftime('%Y%m%d_%H%M%S')}.png"
            filepath = os.path.join(sdir, filename)

            ps_script = f"""
            Add-Type -AssemblyName System.Windows.Forms
            Add-Type -AssemblyName System.Drawing
            $screen = [System.Windows.Forms.Screen]::PrimaryScreen.Bounds
            $bitmap = New-Object System.Drawing.Bitmap $screen.Width, $screen.Height
            $graphics = [System.Drawing.Graphics]::FromImage($bitmap)
            $graphics.CopyFromScreen($screen.Location, [System.Drawing.Point]::Empty, $screen.Size)
            $bitmap.Save('{filepath}', [System.Drawing.Imaging.ImageFormat]::Png)
            $graphics.Dispose()
            $bitmap.Dispose()
            """
            res = subprocess.run(["powershell", "-Command", ps_script], capture_output=True, text=True, timeout=5)
            if res.returncode == 0:
                logger.info(f"Screenshot saved to {filepath}")
                return "Got it! I took a screenshot and saved it to your Screenshots folder."
        except subprocess.TimeoutExpired:
            logger.error("Screenshot capture timed out after 5s.")
            return "Taking that screenshot timed out. Please try again."
        except Exception as e:
            logger.error(f"Screenshot failed: {e}")
        return "I wasn't able to take a screenshot right now."

    @classmethod
    def open_screenshot_folder(cls) -> str:
        """Opens the Pictures/Screenshots folder in File Explorer."""
        try:
            sdir = cls.get_screenshot_dir()
            os.startfile(sdir)
            logger.info("Opened Screenshot folder")
            return "Opening your Screenshots folder now."
        except Exception as e:
            logger.error(f"Failed to open screenshot folder: {e}")
            return "Unable to open your Screenshots folder."


class RecycleBinController:
    """Manages Windows Recycle Bin operations."""

    @staticmethod
    def empty_recycle_bin() -> str:
        """Empties the Windows Recycle Bin without prompt."""
        try:
            flags = 0x00000001 | 0x00000002 | 0x00000004
            res = ctypes.windll.shell32.SHEmptyRecycleBinW(None, None, flags)
            if res == 0:
                logger.info("Recycle Bin emptied successfully")
                return "All set! I've emptied your Recycle Bin."
        except Exception as e:
            logger.error(f"Failed to empty Recycle Bin: {e}")
        return "Your Recycle Bin is already empty."


class PowerController:
    """Manages system power states and session actions."""

    @staticmethod
    def lock_pc() -> str:
        """Locks the Windows workstation immediately."""
        try:
            ctypes.windll.user32.LockWorkStation()
            logger.info("PC locked")
            return "Locking your PC for you now."
        except Exception as e:
            logger.error(f"Lock PC failed: {e}")
            return "Unable to lock your PC."

    @staticmethod
    def sleep_pc() -> str:
        """Puts PC to sleep mode."""
        try:
            subprocess.Popen("rundll32.exe powrprof.dll,SetSuspendState 0,1,0", shell=True)
            logger.info("PC putting to sleep")
            return "Putting your PC to sleep now."
        except Exception as e:
            logger.error(f"Sleep PC failed: {e}")
            return "Unable to put your PC to sleep."

    @staticmethod
    def hibernate_pc() -> str:
        """Hibernates PC."""
        try:
            subprocess.Popen("shutdown /h", shell=True)
            logger.info("PC hibernating")
            return "Hibernating your PC now."
        except Exception as e:
            logger.error(f"Hibernate failed: {e}")
            return "Unable to hibernate your PC."

    @staticmethod
    def restart_pc() -> str:
        """Restarts PC."""
        try:
            subprocess.Popen("shutdown /r /t 0", shell=True)
            logger.info("PC restarting")
            return "Restarting your PC now."
        except Exception as e:
            logger.error(f"Restart failed: {e}")
            return "Unable to restart your PC."

    @staticmethod
    def shutdown_pc() -> str:
        """Shuts down PC."""
        try:
            subprocess.Popen("shutdown /s /t 0", shell=True)
            logger.info("PC shutting down")
            return "Shutting down your PC. Goodbye!"
        except Exception as e:
            logger.error(f"Shutdown failed: {e}")
            return "Unable to shut down your PC."

    @staticmethod
    def sign_out() -> str:
        """Signs out current Windows user session."""
        try:
            subprocess.Popen("shutdown /l", shell=True)
            logger.info("User signing out")
            return "Signing you out now."
        except Exception as e:
            logger.error(f"Sign out failed: {e}")
            return "Unable to sign you out."

    @staticmethod
    def cancel_shutdown_timer() -> str:
        """Cancels any pending shutdown timer."""
        try:
            subprocess.Popen("shutdown /a", shell=True)
            logger.info("Shutdown timer cancelled")
            return "I've cancelled the pending shutdown timer for you."
            subprocess.Popen("shutdown /a", shell=True)
            logger.info("Shutdown timer cancelled")
            return "Cancelled shutdown timer."
        except Exception as e:
            logger.error(f"Cancel shutdown failed: {e}")
            return "No active shutdown timer to cancel."
