"""
window_controller.py - Window State & Application Lifecycle Controller for ECHO.

Provides functions to minimize, maximize, restore, bring to front, switch,
close, force close, and restart desktop application windows using User32 Win32 API
and Windows COM interfaces with strict application disambiguation (e.g. WhatsApp vs WhatsApp Beta).
"""

import os
import time
import ctypes
import logging
import subprocess
from typing import Optional, List

logger = logging.getLogger("ECHO.WindowController")

# Win32 API User32 handles
user32 = ctypes.windll.user32

# Window Show Commands
SW_HIDE = 0
SW_SHOWNORMAL = 1
SW_SHOWMINIMIZED = 2
SW_MAXIMIZE = 3
SW_RESTORE = 9

EnumWindowsProc = ctypes.WINFUNCTYPE(ctypes.c_bool, ctypes.c_void_p, ctypes.c_void_p)


class WindowController:
    """Manages window manipulation and lifecycle actions for Windows applications."""

    @staticmethod
    def _find_window_handles(app_name: str) -> List[int]:
        """
        Finds visible top-level window handles (HWNDs) matching app_name with strict
        disambiguation between 'WhatsApp' and 'WhatsApp Beta'.

        Args:
            app_name (str): Target application display name or query.

        Returns:
            List[int]: List of matching HWND integers.
        """
        matching_hwnds: List[int] = []
        clean_target = app_name.lower().strip()
        is_beta_target = "beta" in clean_target

        def enum_callback(hwnd: int, extra: int) -> bool:
            if user32.IsWindowVisible(hwnd):
                length = user32.GetWindowTextLengthW(hwnd)
                if length > 0:
                    buffer = ctypes.create_unicode_buffer(length + 1)
                    user32.GetWindowTextW(hwnd, buffer, length + 1)
                    title = buffer.value.strip()
                    title_lower = title.lower()

                    if "whatsapp" in title_lower:
                        if is_beta_target:
                            if "beta" in title_lower:
                                logger.info(f"[WHATSAPP] Selected window: {title}")
                                matching_hwnds.append(hwnd)
                            else:
                                logger.info(f"[WHATSAPP] Rejected window: {title} (Requested: WhatsApp Beta)")
                        else:
                            if "beta" in title_lower:
                                logger.info(f"[WHATSAPP] Rejected window: {title} (Requested: WhatsApp)")
                            else:
                                logger.info(f"[WHATSAPP] Selected window: {title}")
                                matching_hwnds.append(hwnd)
                    elif clean_target in title_lower or title_lower in clean_target:
                        matching_hwnds.append(hwnd)
            return True

        user32.EnumWindows(EnumWindowsProc(enum_callback), 0)
        return matching_hwnds

    @classmethod
    def minimize_app(cls, app_name: str) -> str:
        """Minimizes the specified application window."""
        hwnds = cls._find_window_handles(app_name)
        if not hwnds:
            return f"I couldn't find an active window for {app_name}."

        for hwnd in hwnds:
            user32.ShowWindow(hwnd, SW_SHOWMINIMIZED)
        logger.info(f"Minimized window for {app_name}")
        return f"Minimized {app_name} for you."

    @classmethod
    def maximize_app(cls, app_name: str) -> str:
        """Maximizes the specified application window."""
        hwnds = cls._find_window_handles(app_name)
        if not hwnds:
            return f"I couldn't find an active window for {app_name}."

        for hwnd in hwnds:
            user32.ShowWindow(hwnd, SW_MAXIMIZE)
            user32.SetForegroundWindow(hwnd)
        logger.info(f"Maximized window for {app_name}")
        return f"Maximized {app_name} for you."

    @staticmethod
    def ensure_maximized_and_foreground(hwnd: int) -> bool:
        """
        Ensures HWND is brought to foreground, checks if maximized via IsZoomed,
        maximizes it if restored, and waits for layout stabilization.
        """
        # 1. Check & Bring to Foreground
        fore_hwnd = user32.GetForegroundWindow()
        if fore_hwnd != hwnd:
            user32.ShowWindow(hwnd, SW_RESTORE)
            user32.SetForegroundWindow(hwnd)
            user32.BringWindowToTop(hwnd)
            time.sleep(0.3)

        fg_after = user32.GetForegroundWindow()
        if fg_after == hwnd:
            logger.info(f"[WHATSAPP] Foreground successful")
        else:
            logger.info(f"[WHATSAPP] Foreground set for HWND: {hwnd}")

        # 2. Check IsZoomed & Maximize
        is_zoomed = bool(user32.IsZoomed(hwnd))
        if is_zoomed:
            logger.info("[WHATSAPP] Window already maximized")
        else:
            logger.info(f"[WHATSAPP] Maximizing window HWND: {hwnd}")
            user32.ShowWindow(hwnd, SW_MAXIMIZE)
            time.sleep(1.0)  # Wait for resize animation to finish
            if bool(user32.IsZoomed(hwnd)):
                logger.info("[WHATSAPP] Window maximized")
            else:
                logger.info("[WHATSAPP] Window resize command sent")

        # 3. Wait for layout stabilization
        logger.info("[WHATSAPP] Waiting for layout stabilization")
        time.sleep(0.5)
        return True

    @classmethod
    def restore_app(cls, app_name: str) -> str:
        """Restores a minimized or maximized application window to normal size."""
        hwnds = cls._find_window_handles(app_name)
        if not hwnds:
            return f"I couldn't find an active window for {app_name}."

        for hwnd in hwnds:
            user32.ShowWindow(hwnd, SW_RESTORE)
            user32.SetForegroundWindow(hwnd)
        logger.info(f"Restored window for {app_name}")
        return f"Restored {app_name} for you."

    @classmethod
    def bring_to_front(cls, app_name: str) -> str:
        """Brings the specified application window to the foreground."""
        hwnds = cls._find_window_handles(app_name)
        if not hwnds:
            return f"I couldn't find an active window for {app_name}."

        for hwnd in hwnds:
            user32.ShowWindow(hwnd, SW_SHOWNORMAL)
            user32.SetForegroundWindow(hwnd)
        logger.info(f"Brought {app_name} to front")
        return f"Brought {app_name} to the front for you."

    @classmethod
    def minimize_all_windows(cls) -> str:
        """Minimizes all open windows using Windows shell object."""
        try:
            cmd = '(New-Object -ComObject Shell.Application).MinimizeAll()'
            subprocess.run(["powershell", "-Command", cmd], capture_output=True, text=True)
            logger.info("Minimized all windows")
            return "Minimized all open windows for you."
        except Exception as e:
            logger.error(f"Failed to minimize all windows: {e}")
            return "Failed to minimize all windows."

    @classmethod
    def show_desktop(cls) -> str:
        """Toggles Show Desktop on Windows."""
        try:
            cmd = '(New-Object -ComObject Shell.Application).ToggleDesktop()'
            subprocess.run(["powershell", "-Command", cmd], capture_output=True, text=True)
            logger.info("Toggled show desktop")
            return "Showing your desktop now."
        except Exception as e:
            logger.error(f"Failed to show desktop: {e}")
            return "Failed to show desktop."

    @classmethod
    def cascade_windows(cls) -> str:
        """Cascades all open windows."""
        try:
            cmd = '(New-Object -ComObject Shell.Application).CascadeWindows()'
            subprocess.run(["powershell", "-Command", cmd], capture_output=True, text=True)
            logger.info("Cascaded windows")
            return "Cascaded all open windows for you."
        except Exception as e:
            logger.error(f"Failed to cascade windows: {e}")
            return "Failed to cascade windows."

    @classmethod
    def tile_windows(cls) -> str:
        """Tiles all open windows horizontally."""
        try:
            cmd = '(New-Object -ComObject Shell.Application).TileHorizontally()'
            subprocess.run(["powershell", "-Command", cmd], capture_output=True, text=True)
            logger.info("Tiled windows")
            return "Tiled your open windows for you."
        except Exception as e:
            logger.error(f"Failed to tile windows: {e}")
            return "Failed to tile windows."
