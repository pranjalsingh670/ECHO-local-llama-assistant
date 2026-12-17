import ctypes
import subprocess
import logging
from typing import List

logger = logging.getLogger("ECHO.WindowController")
user32 = ctypes.windll.user32
SW_SHOWMINIMIZED = 2
SW_MAXIMIZE = 3


class WindowController:
    @staticmethod
    def _find_window_handles(app_name: str) -> List[int]:
        handles: List[int] = []
        target = app_name.lower().strip()

        def enum_cb(hwnd, _):
            if user32.IsWindowVisible(hwnd):
                length = user32.GetWindowTextLengthW(hwnd)
                if length > 0:
                    buf = ctypes.create_unicode_buffer(length + 1)
                    user32.GetWindowTextW(hwnd, buf, length + 1)
                    if target in buf.value.lower():
                        handles.append(hwnd)
            return True

        cb_type = ctypes.WINFUNCTYPE(ctypes.c_bool, ctypes.c_void_p, ctypes.c_void_p)
        user32.EnumWindows(cb_type(enum_cb), 0)
        return handles

    @classmethod
    def minimize_app(cls, app_name: str) -> str:
        hwnds = cls._find_window_handles(app_name)
        if not hwnds:
            return f"Unable to find active window for {app_name}."
        for hwnd in hwnds:
            user32.ShowWindow(hwnd, SW_SHOWMINIMIZED)
        return f"{app_name} has been minimized."

    @classmethod
    def maximize_app(cls, app_name: str) -> str:
        hwnds = cls._find_window_handles(app_name)
        if not hwnds:
            return f"Unable to find active window for {app_name}."
        for hwnd in hwnds:
            user32.ShowWindow(hwnd, SW_MAXIMIZE)
            user32.SetForegroundWindow(hwnd)
        return f"{app_name} has been maximized."

    @classmethod
    def restore_app(cls, app_name: str) -> str:
        hwnds = cls._find_window_handles(app_name)
        if not hwnds:
            return f"Unable to find active window for {app_name}."
        for hwnd in hwnds:
            user32.ShowWindow(hwnd, 9)
            user32.SetForegroundWindow(hwnd)
        return f"{app_name} has been restored."

    @classmethod
    def bring_to_front(cls, app_name: str) -> str:
        hwnds = cls._find_window_handles(app_name)
        if not hwnds:
            return f"Unable to find active window for {app_name}."
        for hwnd in hwnds:
            user32.ShowWindow(hwnd, 1)
            user32.SetForegroundWindow(hwnd)
        return f"Switched to {app_name}."

    @classmethod
    def minimize_all_windows(cls) -> str:
        subprocess.run(["powershell", "-Command", "(New-Object -ComObject Shell.Application).MinimizeAll()"], capture_output=True)
        return "Minimized all windows."

    @classmethod
    def show_desktop(cls) -> str:
        subprocess.run(["powershell", "-Command", "(New-Object -ComObject Shell.Application).ToggleDesktop()"], capture_output=True)
        return "Showing desktop."

    @classmethod
    def cascade_windows(cls) -> str:
        subprocess.run(["powershell", "-Command", "(New-Object -ComObject Shell.Application).CascadeWindows()"], capture_output=True)
        return "Windows cascaded."

    @classmethod
    def tile_windows(cls) -> str:
        subprocess.run(["powershell", "-Command", "(New-Object -ComObject Shell.Application).TileHorizontally()"], capture_output=True)
        return "Windows tiled."
