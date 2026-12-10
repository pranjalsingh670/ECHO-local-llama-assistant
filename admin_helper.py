import ctypes
import logging

logger = logging.getLogger("ECHO.AdminHelper")


def is_admin() -> bool:
    """Checks if the current Python process has Windows Administrator privileges."""
    try:
        return bool(ctypes.windll.shell32.IsUserAnAdmin())
    except Exception:
        return False
