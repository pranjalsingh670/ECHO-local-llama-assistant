"""
admin_helper.py - On-Demand UAC Elevation Helper for ECHO (with 5s Timeout Protection).

Provides functions to check for Administrator privileges and execute commands
requiring elevation via standard Windows UAC prompt on-demand without requiring the main
ECHO process to run elevated. Enforces a strict 5-second timeout on all subprocess calls.
"""

import os
import sys
import ctypes
import tempfile
import logging
import subprocess
from typing import Tuple

logger = logging.getLogger("ECHO.AdminHelper")


def is_admin() -> bool:
    """
    Checks if the current Python process is running with Administrator privileges.

    Returns:
        bool: True if process is elevated, False otherwise.
    """
    try:
        return ctypes.windll.shell32.IsUserAnAdmin() != 0
    except Exception:
        return False


def run_cmd_elevated(command: str, timeout_seconds: int = 5) -> Tuple[bool, str]:
    """
    Executes a Windows command requiring Administrator privileges with a 5-second timeout limit.
    If ECHO is already running as Admin, executes directly.
    Otherwise, prompts the user with Windows UAC (-Verb RunAs) to elevate on-demand.

    Args:
        command (str): Command to execute.
        timeout_seconds (int): Execution timeout in seconds (default: 5s).

    Returns:
        Tuple[bool, str]: (Success status, Result or Error message)
    """
    # 1. If already running elevated, execute directly
    if is_admin():
        try:
            res = subprocess.run(command, capture_output=True, text=True, shell=True, timeout=timeout_seconds)
            if res.returncode == 0:
                return True, res.stdout.strip()
            return False, res.stderr.strip() or f"Command failed with code {res.returncode}"
        except subprocess.TimeoutExpired:
            logger.error(f"Elevated command timed out after {timeout_seconds}s: {command}")
            return False, "ECHO: The requested system command timed out."
        except Exception as e:
            return False, str(e)

    # 2. If not elevated, request UAC elevation via PowerShell Start-Process -Verb RunAs
    logger.info(f"Command requires elevation. Requesting Windows UAC prompt for: {command}")

    temp_dir = tempfile.gettempdir()
    output_file = os.path.join(temp_dir, "echo_elevated_out.txt")
    if os.path.exists(output_file):
        try:
            os.remove(output_file)
        except Exception:
            pass

    escaped_cmd = command.replace('"', '`"')
    ps_cmd = (
        f'Start-Process cmd.exe -ArgumentList "/c {escaped_cmd} > `"{output_file}`" 2>&1" '
        f'-Verb RunAs -Wait -WindowStyle Hidden'
    )

    try:
        res = subprocess.run(["powershell", "-Command", ps_cmd], capture_output=True, text=True, timeout=timeout_seconds)

        if "cancelled" in res.stderr.lower() or (res.returncode != 0 and not os.path.exists(output_file)):
            logger.warning("User declined/cancelled Windows UAC prompt.")
            return False, "Administrator permission was declined. Command not executed."

        if os.path.exists(output_file):
            with open(output_file, "r", encoding="utf-8", errors="ignore") as f:
                output_text = f.read().strip()
            try:
                os.remove(output_file)
            except Exception:
                pass

            if "access is denied" in output_text.lower() or "requires elevation" in output_text.lower():
                return False, "Administrator permission was declined. Command not executed."

            return True, output_text if output_text else "Executed with Administrator privileges."

        return False, "Administrator permission was declined. Command not executed."

    except subprocess.TimeoutExpired:
        logger.error(f"UAC elevation process timed out after {timeout_seconds}s.")
        return False, "ECHO: The requested system command timed out."
    except Exception as e:
        logger.error(f"UAC elevation error: {e}")
        return False, "Administrator permission was declined. Command not executed."
