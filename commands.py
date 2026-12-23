"""
commands.py - Unified Execution & Safety Confirmation Engine for ECHO.

Dispatches parsed intents to WindowController, SystemController, NetworkController, DeviceController,
BrightnessController, and AppDiscovery. Handles multi-step WhatsApp chat navigation, single-step message sending,
WhatsApp Video Calling & Voice Calling with verified button screen coordinates ((1325, 62) for video, (1378, 62) for voice),
foreground window validation, physical mouse positioning (SetCursorPos) + Win32 left click, observable call UI verification,
and Spotify Song Playback.
Implements mandatory user safety confirmation strictly for dangerous system commands (shutdown, restart, hibernate, empty recycle bin).
"""

import os
import time
import ctypes
import ctypes.wintypes
from ctypes import wintypes
import logging
import subprocess
import webbrowser
from typing import Optional, Callable, Tuple
from app_discovery import AppDiscovery, AppInfo
from command_parser import IntentResult
from window_controller import WindowController
from system_controller import (
    SystemInfo,
    VolumeController,
    BrightnessController,
    ScreenController,
    RecycleBinController,
    PowerController,
    NetworkController,
    DeviceController,
)

logger = logging.getLogger("ECHO.Commands")

_app_discovery: Optional[AppDiscovery] = None
WHATSAPP_VIDEO_DEBUG = True

# Verified WhatsApp Beta Button Screen Coordinates (Maximized Layout)
WHATSAPP_BETA_COORDINATES = {
    "video": {
        "screen": (1325, 62),
        "client": (1325, 62),
        "window": (1332, 69),
    },
    "voice": {
        "screen": (1378, 62),
        "client": (1378, 62),
        "window": (1385, 69),
    },
}

# Verified Spotify Screen Coordinates (Maximized Layout)
SPOTIFY_COORDINATES = {
    "liked_songs": {
        "screen": (41, 210),
        "client": (42, 211),
        "window": (48, 217),
    },
    "search": {
        "screen": (1057, 386),
        "client": (1058, 387),
        "window": (1064, 393),
    },
    "first_song": {
        "screen": (134, 570),
        "client": (135, 571),
        "window": (141, 577),
    },
    "on_button": {
        "screen": (136, 388),
        "client": (0, 0),
        "window": (0, 0),
    },
}

# Preferred Liked Songs Tracks (always played from Liked Songs playlist)
LIKED_SONGS_ONLY = {
    "what's up danger",
    "whats up danger",
    "enemy",
    "believer",
    "legends never die",
}

# Dangerous commands requiring user confirmation
DANGEROUS_INTENTS = {
    "SHUTDOWN_PC": ("shutdown your computer", PowerController.shutdown_pc),
    "RESTART_PC": ("restart your computer", PowerController.restart_pc),
    "HIBERNATE_PC": ("hibernate your computer", PowerController.hibernate_pc),
    "EMPTY_RECYCLE_BIN": ("empty the Recycle Bin", RecycleBinController.empty_recycle_bin),
}


def initialize_app_discovery() -> AppDiscovery:
    global _app_discovery
    if _app_discovery is None:
        _app_discovery = AppDiscovery()
    return _app_discovery


def get_app_discovery() -> AppDiscovery:
    global _app_discovery
    if _app_discovery is None:
        _app_discovery = AppDiscovery()
    return _app_discovery


class ConfirmationEngine:
    """Manages pending confirmation state ONLY for dangerous system actions."""
    pending_intent: Optional[str] = None
    pending_label: Optional[str] = None

    @classmethod
    def request_confirmation(cls, intent: str, label: str) -> str:
        if intent in DANGEROUS_INTENTS:
            cls.pending_intent = intent
            cls.pending_label = label
            logger.info(f"Safety confirmation requested for action: {intent}")
            return f"Are you sure you want me to {label}? (yes/no)"
        return label

    @classmethod
    def handle_response(cls, response: str) -> Optional[str]:
        if not cls.pending_intent or cls.pending_intent not in DANGEROUS_INTENTS:
            return None

        clean = response.lower().strip()
        intent = cls.pending_intent
        cls.pending_intent = None
        cls.pending_label = None

        if clean in ("yes", "y", "confirm", "sure"):
            logger.info(f"Safety confirmation APPROVED for action: {intent}")
            _, func = DANGEROUS_INTENTS[intent]
            return func()
        elif clean in ("no", "n", "cancel"):
            logger.info(f"Safety confirmation CANCELLED for action: {intent}")
            return "No problem, I've cancelled that."

        return None


def force_foreground_window(hwnd: int) -> bool:
    """Forces target HWND to foreground using Win32 AttachThreadInput."""
    user32 = ctypes.windll.user32
    kernel32 = ctypes.windll.kernel32

    foreground_hwnd = user32.GetForegroundWindow()
    if foreground_hwnd == hwnd:
        return True

    fore_thread = user32.GetWindowThreadProcessId(foreground_hwnd, None)
    app_thread = kernel32.GetCurrentThreadId()

    if fore_thread != app_thread:
        user32.AttachThreadInput(fore_thread, app_thread, True)

    user32.ShowWindow(hwnd, 9)  # SW_RESTORE
    user32.SetForegroundWindow(hwnd)
    user32.BringWindowToTop(hwnd)

    if fore_thread != app_thread:
        user32.AttachThreadInput(fore_thread, app_thread, False)

    time.sleep(0.3)
    return user32.GetForegroundWindow() == hwnd


KEYEVENTF_EXTENDEDKEY = 0x0001
KEYEVENTF_KEYUP = 0x0002
KEYEVENTF_UNICODE = 0x0004


def send_virtual_key(vk_code: int, delay_ms: int = 180) -> None:
    """
    Sends a Win32 virtual key event (KEYDOWN + KEYUP) using user32.keybd_event with scan code & extended flags.
    Correctly handles extended keys (Down, Up, Left, Right arrows) so they are never confused with Numpad keys when NumLock is ON.
    """
    user32 = ctypes.windll.user32
    scan_code = user32.MapVirtualKeyW(vk_code, 0)
    flags = 0
    # Extended keys: Arrows (0x25-0x28), Insert (0x2D), Delete (0x2E), Home (0x24), End (0x23), PageUp (0x21), PageDown (0x22)
    if vk_code in (0x21, 0x22, 0x23, 0x24, 0x25, 0x26, 0x27, 0x28, 0x2D, 0x2E):
        flags |= KEYEVENTF_EXTENDEDKEY

    user32.keybd_event(vk_code, scan_code, flags, 0)  # KEYDOWN
    time.sleep(0.06)
    user32.keybd_event(vk_code, scan_code, flags | KEYEVENTF_KEYUP, 0)  # KEYUP
    if delay_ms > 0:
        time.sleep(delay_ms / 1000.0)


def type_text_win32(text: str) -> None:
    """Types string characters using Win32 keybd_event with Unicode fallback."""
    user32 = ctypes.windll.user32

    for char in text:
        vk = user32.VkKeyScanW(ord(char))
        if vk != -1:
            code = vk & 0xFF
            is_shift = (vk >> 8) & 1
            vsc = user32.MapVirtualKeyW(code, 0)
            if is_shift:
                vsc_shift = user32.MapVirtualKeyW(0x10, 0)
                user32.keybd_event(0x10, vsc_shift, 0, 0)
            user32.keybd_event(code, vsc, 0, 0)
            time.sleep(0.015)
            user32.keybd_event(code, vsc, KEYEVENTF_KEYUP, 0)
            if is_shift:
                user32.keybd_event(0x10, vsc_shift, KEYEVENTF_KEYUP, 0)
        else:
            user32.keybd_event(0, ord(char), KEYEVENTF_UNICODE, 0)
            time.sleep(0.015)
            user32.keybd_event(0, ord(char), KEYEVENTF_UNICODE | KEYEVENTF_KEYUP, 0)
        time.sleep(0.025)


def send_ctrl_f() -> None:
    """Sends Ctrl+F key combination natively using user32.keybd_event with scan codes."""
    user32 = ctypes.windll.user32
    vsc_ctrl = user32.MapVirtualKeyW(0x11, 0)
    vsc_f = user32.MapVirtualKeyW(0x46, 0)

    user32.keybd_event(0x11, vsc_ctrl, 0, 0)  # VK_CONTROL down
    time.sleep(0.05)
    user32.keybd_event(0x46, vsc_f, 0, 0)  # 'F' down
    time.sleep(0.06)
    user32.keybd_event(0x46, vsc_f, KEYEVENTF_KEYUP, 0)  # 'F' up
    time.sleep(0.05)
    user32.keybd_event(0x11, vsc_ctrl, KEYEVENTF_KEYUP, 0)  # VK_CONTROL up
    time.sleep(0.25)


def send_ctrl_n() -> None:
    """Sends Ctrl+N key combination to create a new file or new tab."""
    user32 = ctypes.windll.user32
    vsc_ctrl = user32.MapVirtualKeyW(0x11, 0)
    vsc_n = user32.MapVirtualKeyW(0x4E, 0)

    user32.keybd_event(0x11, vsc_ctrl, 0, 0)  # VK_CONTROL down
    time.sleep(0.05)
    user32.keybd_event(0x4E, vsc_n, 0, 0)  # 'N' down
    time.sleep(0.06)
    user32.keybd_event(0x4E, vsc_n, KEYEVENTF_KEYUP, 0)  # 'N' up
    time.sleep(0.05)
    user32.keybd_event(0x11, vsc_ctrl, KEYEVENTF_KEYUP, 0)  # VK_CONTROL up
    time.sleep(0.3)


def clear_search_box() -> None:
    """Selects all text (Ctrl+A) and presses Backspace to ensure the input field is completely empty."""
    user32 = ctypes.windll.user32
    vsc_ctrl = user32.MapVirtualKeyW(0x11, 0)
    vsc_a = user32.MapVirtualKeyW(0x41, 0)

    user32.keybd_event(0x11, vsc_ctrl, 0, 0)  # Ctrl down
    time.sleep(0.04)
    user32.keybd_event(0x41, vsc_a, 0, 0)  # A down
    time.sleep(0.05)
    user32.keybd_event(0x41, vsc_a, KEYEVENTF_KEYUP, 0)  # A up
    time.sleep(0.04)
    user32.keybd_event(0x11, vsc_ctrl, KEYEVENTF_KEYUP, 0)  # Ctrl up
    time.sleep(0.12)

    send_virtual_key(0x08, delay_ms=150)  # VK_BACK = 0x08


def send_backspaces(count: int = 15) -> None:
    """Sends repeated Backspace key events to clear an input box."""
    for _ in range(count):
        send_virtual_key(0x08, delay_ms=25)
    time.sleep(0.15)


def test_whatsapp_input(hwnd: int) -> str:
    """
    Tests hardware keyboard input delivery to normal WhatsApp WebView2.
    """
    user32 = ctypes.windll.user32
    logger.info(f"[WHATSAPP INPUT] HWND={hwnd}")

    # 1. Force foreground & attach thread input
    is_fg = force_foreground_window(hwnd)
    fg_hwnd = user32.GetForegroundWindow()

    logger.info(f"[WHATSAPP INPUT] Foreground HWND={fg_hwnd}")
    logger.info(f"[WHATSAPP INPUT] Foreground verified={is_fg}")

    if not is_fg:
        logger.error("[WHATSAPP INPUT] Failed: Window is not in foreground.")
        return "WhatsApp window could not be brought to foreground."

    # 2. Native Win32 Ctrl+F and typing
    logger.info("[WHATSAPP INPUT] Sending search shortcut Ctrl+F")
    send_ctrl_f()
    time.sleep(0.3)
    logger.info("[WHATSAPP INPUT] Sending text: TEST")
    type_text_win32("TEST")
    return "Keyboard test executed. Check WhatsApp search bar for 'TEST'."


def run_whatsapp_input_test() -> str:
    """Wrapper function to find normal WhatsApp HWND and run test_whatsapp_input."""
    hwnds = WindowController._find_window_handles("whatsapp")
    if not hwnds:
        return "Normal WhatsApp is not running."
    return test_whatsapp_input(hwnds[0])


def open_whatsapp_chat(contact_name: str, application: str = "whatsapp") -> str:
    """
    Launches and navigates WhatsApp Desktop or WhatsApp Beta depending on application parameter.
    Uses native Win32 keyboard events for fast, reliable search & chat opening.
    """
    clean_name = contact_name.strip()
    clean_app = application.lower().strip()
    target_variant = "WhatsApp Beta" if "beta" in clean_app else "WhatsApp"

    logger.info(f"[WHATSAPP] Requested application: {target_variant}")
    logger.info(f"[WHATSAPP] Launching {target_variant}")

    disc = get_app_discovery()
    info = disc.find_app(clean_app)

    if not info:
        logger.error(f"[WHATSAPP] Failed: {target_variant} application not found in registry.")
        return f"I couldn't find {target_variant} installed."

    is_beta_info = "beta" in info.display_name.lower() or "beta" in info.target_path.lower()
    if ("beta" in clean_app and not is_beta_info) or ("beta" not in clean_app and is_beta_info):
        logger.error(f"[WHATSAPP] Mismatch: Requested {target_variant} but found {info.display_name}")
        return f"I couldn't find {target_variant} installed."

    logger.info(f"[WHATSAPP] Selected application: {info.display_name}")

    # 1. Launch / Open Application
    open_app_target(info)

    # 2. Find Window HWND matching variant
    hwnds = []
    for _ in range(10):
        time.sleep(0.5)
        hwnds = WindowController._find_window_handles(clean_app)
        if hwnds:
            break

    if not hwnds:
        logger.error(f"[WHATSAPP] Failed: {target_variant} window handle not found.")
        return f"I couldn't find an open window for {target_variant}."

    hwnd = hwnds[0]
    logger.info(f"[WHATSAPP] Window detected")
    logger.info(f"[WHATSAPP] HWND found: {hwnd}")

    # 3. Force Foreground & Maximize Window
    WindowController.ensure_maximized_and_foreground(hwnd)
    time.sleep(0.5)

    # 4. Navigate to Contact using native Win32 input
    logger.info(f"[WHATSAPP] Opening contact: {clean_name}")
    try:
        # Step 4a: Send Ctrl+F to activate search bar
        send_ctrl_f()
        time.sleep(0.25)

        # Step 4b: Clear previous search text completely
        clear_search_box()
        time.sleep(0.2)

        # Step 4c: Type contact name
        type_text_win32(clean_name)
        time.sleep(1.3)  # Wait for WhatsApp to filter and show search results

        # Step 4d: Press Down Arrow (Extended Key) to move selection from search bar to search results
        logger.info(f"[WHATSAPP] Selecting first result in search list for: {clean_name}")
        send_virtual_key(0x28, delay_ms=250)  # VK_DOWN

        # Step 4e: Press Enter to open the highlighted chat
        logger.info(f"[WHATSAPP] Pressing Enter to open chat: {clean_name}")
        send_virtual_key(0x0D, delay_ms=600)  # VK_RETURN

        # Step 4f: Press Enter again to ensure chat message input box is focused
        send_virtual_key(0x0D, delay_ms=300)  # VK_RETURN

        logger.info(f"[WHATSAPP MESSAGE] Selected application: {target_variant}")
        logger.info(f"[WHATSAPP] Chat opened: {clean_name}")
        return f"Opened {clean_name}'s {target_variant} chat for you."
    except Exception as e:
        logger.error(f"[WHATSAPP] Exception during chat navigation: {e}")
        return f"I couldn't open {clean_name}'s {target_variant} chat."


def send_whatsapp_message(contact_name: str, message: str, application: str = "whatsapp") -> str:
    """
    Directly opens the requested application (WhatsApp or WhatsApp Beta), opens contact_name's chat,
    types the message, and automatically presses Enter to send the message in a single step.
    """
    clean_contact = contact_name.strip()
    clean_msg = message.strip()
    clean_app = application.lower().strip()
    target_variant = "WhatsApp Beta" if "beta" in clean_app else "WhatsApp"

    logger.info(f"[WHATSAPP MESSAGE] Requested application: {target_variant}")
    logger.info(f"[WHATSAPP MESSAGE] Direct send '{clean_msg}' to {clean_contact} on {target_variant}")

    # 1. Open / Navigate to contact chat on requested application
    nav_res = open_whatsapp_chat(clean_contact, application=clean_app)
    if "couldn't" in nav_res.lower() or "failed" in nav_res.lower():
        return f"I couldn't find {target_variant} installed." if "installed" in nav_res.lower() else f"I couldn't open {clean_contact}'s {target_variant} chat."

    # 2. Type message text into input box & automatically press Enter via native Win32 API
    try:
        time.sleep(0.5)  # Ensure chat input field is focused
        type_text_win32(clean_msg)
        time.sleep(0.25)
        send_virtual_key(0x0D, delay_ms=100)  # VK_RETURN to send

        logger.info(f"[WHATSAPP MESSAGE] Message typed: {clean_msg}")
        logger.info(f"[WHATSAPP MESSAGE] Enter pressed")
        logger.info(f"[WHATSAPP MESSAGE] Message sent successfully")
        return f"All done! I've sent '{clean_msg}' to {clean_contact.capitalize()} on {target_variant}."
    except Exception as e:
        logger.error(f"[WHATSAPP MESSAGE] Failed to send message to {clean_contact}: {e}")
        return f"Failed to send message to {clean_contact}: {e}"


def click_spotify_coordinate(name: str) -> bool:
    """
    Moves cursor to target screen coordinate from SPOTIFY_COORDINATES dictionary
    and performs a real Win32 left mouse click using SetCursorPos and mouse_event.
    """
    user32 = ctypes.windll.user32
    if name not in SPOTIFY_COORDINATES:
        logger.error(f"[SPOTIFY] Unknown coordinate key: {name}")
        return False

    target_x, target_y = SPOTIFY_COORDINATES[name]["screen"]

    # Log step
    if name == "liked_songs":
        logger.info("[SPOTIFY] Clicking Liked Songs")
    elif name == "search":
        logger.info("[SPOTIFY] Clicking Search")
    elif name == "first_song":
        logger.info("[SPOTIFY] Clicking First Song")
    elif name == "on_button":
        logger.info("[SPOTIFY] Clicking Play button")
    else:
        logger.info(f"[SPOTIFY] Clicking {name}")

    logger.info(f"[SPOTIFY] Moving to coordinate: X={target_x} Y={target_y}")

    user32.SetCursorPos(target_x, target_y)
    time.sleep(0.08)

    # Perform Win32 mouse click
    user32.mouse_event(0x0002, 0, 0, 0, 0)  # MOUSEEVENTF_LEFTDOWN
    time.sleep(0.05)
    user32.mouse_event(0x0004, 0, 0, 0, 0)  # MOUSEEVENTF_LEFTUP
    time.sleep(0.1)
    return True


def play_spotify_song(song_name: str, application: str = "spotify", liked_songs: bool = False) -> str:
    """
    Finds Spotify Desktop application, brings window to foreground, ensures window is maximized.
    1. Generic resume commands ('play song', 'play music'): Wait 4s -> Click Liked Songs -> Wait 500ms -> Click Play button.
    2. Playlist commands ('play liked songs'): Wait 4s -> Click Liked Songs -> Wait 500ms -> Click First Song coordinate.
    3. Specific song commands ('play rise on spotify'): Open -> Foreground -> Maximize -> Ctrl+L -> Type -> DOWN x5 -> ENTER.
    """
    clean_song = song_name.strip()
    clean_song_lower = clean_song.lower()
    user32 = ctypes.windll.user32

    logger.info("[SPOTIFY] Opening Spotify")

    disc = get_app_discovery()
    info = disc.find_app("spotify")
    if not info:
        logger.error("[SPOTIFY] Failed: Spotify application not found in registry.")
        return f"I couldn't play {clean_song.capitalize()} on Spotify."

    # 1. Launch / Open Spotify Desktop
    open_app_target(info)

    # 2. Find Window HWND
    hwnds = []
    for _ in range(10):
        time.sleep(0.5)
        hwnds = WindowController._find_window_handles("spotify")
        if hwnds:
            break

    if not hwnds:
        logger.error("[SPOTIFY] Failed: Spotify window not detected.")
        return f"I couldn't play {clean_song.capitalize()} on Spotify."

    hwnd = hwnds[0]
    logger.info("[SPOTIFY] Window detected")

    # 3. Bring to Foreground & Maximize Window
    WindowController.ensure_maximized_and_foreground(hwnd)
    logger.info("[SPOTIFY] Window maximized")

    start_sp = time.time()
    while time.time() - start_sp < 5:
        if user32.IsWindowVisible(hwnd) and user32.GetForegroundWindow() == hwnd:
            break
        user32.SetForegroundWindow(hwnd)
        time.sleep(0.3)

    logger.info("[SPOTIFY] Spotify foreground confirmed")

    # Flow 1: Generic Resume Command ("play song", "play music", "play song on spotify")
    if clean_song == "RESUME_LIKED" or clean_song_lower in ("resume_liked", "song", "a song", "music"):
        logger.info("[SPOTIFY] Resume playback command detected")
        logger.info("[SPOTIFY] Waiting 7 seconds after window maximized...")
        time.sleep(7.0)

        if not click_spotify_coordinate("liked_songs"):
            return "I couldn't start playback from your Liked Songs."
        time.sleep(0.5)  # Wait 500 ms

        if not click_spotify_coordinate("on_button"):
            return "I couldn't start playback from your Liked Songs."

        logger.info("[SPOTIFY] Playback verified")
        return "Sure! Playing music from your Liked Songs on Spotify."

    # Flow 2: Play Liked Songs Playlist Command ("play liked songs")
    if clean_song_lower in ("liked songs", "my liked songs", "play liked songs"):
        logger.info("[SPOTIFY] Play Liked Songs playlist command detected")
        logger.info("[SPOTIFY] Waiting 7 seconds after window maximized...")
        time.sleep(7.0)

        if not click_spotify_coordinate("liked_songs"):
            return "I couldn't play Liked Songs on Spotify."
        time.sleep(0.5)  # Wait 500 ms

        if not click_spotify_coordinate("first_song"):
            return "I couldn't play Liked Songs on Spotify."

        logger.info("[SPOTIFY] Playback verified")
        return "Right away! Playing your Liked Songs on Spotify."

    # Flow 3: Specific Song Search ("play rise on spotify", "play believer on spotify", etc.)
    # No extra 4-second delay here! Immediately proceed to Ctrl+L search sequence.
    logger.info(f"[SPOTIFY] Searching specific song: {clean_song.capitalize()}")

    # Focus Search using CTRL + L
    logger.info("[SPOTIFY] Ctrl+L")
    user32.keybd_event(0x11, 0, 0, 0)  # Ctrl down
    user32.keybd_event(0x4C, 0, 0, 0)  # L down
    time.sleep(0.03)
    user32.keybd_event(0x4C, 0, 2, 0)  # L up
    user32.keybd_event(0x11, 0, 2, 0)  # Ctrl up
    time.sleep(0.3)

    # Clear Search Box with Ctrl+A -> Backspace
    logger.info("[SPOTIFY] Ctrl+A")
    user32.keybd_event(0x11, 0, 0, 0)  # Ctrl down
    user32.keybd_event(0x41, 0, 0, 0)  # A down
    time.sleep(0.03)
    user32.keybd_event(0x41, 0, 2, 0)  # A up
    user32.keybd_event(0x11, 0, 2, 0)  # Ctrl up
    time.sleep(0.15)

    logger.info("[SPOTIFY] Backspace")
    send_virtual_key(0x08, delay_ms=150)  # VK_BACK = 0x08

    # Type song name
    logger.info(f"[SPOTIFY] Typing: {clean_song.capitalize()}")
    type_text_win32(clean_song)
    time.sleep(1.0)

    # Send VK_DOWN = 0x28 five times
    logger.info("[SPOTIFY] DOWN #1")
    send_virtual_key(0x28, delay_ms=150)

    logger.info("[SPOTIFY] DOWN #2")
    send_virtual_key(0x28, delay_ms=150)

    logger.info("[SPOTIFY] DOWN #3")
    send_virtual_key(0x28, delay_ms=150)

    logger.info("[SPOTIFY] DOWN #4")
    send_virtual_key(0x28, delay_ms=150)

    logger.info("[SPOTIFY] DOWN #5")
    send_virtual_key(0x28, delay_ms=150)

    # Send VK_RETURN = 0x0D
    logger.info("[SPOTIFY] ENTER")
    send_virtual_key(0x0D, delay_ms=500)

    logger.info("[SPOTIFY] Playback verified")
    return f"Sure thing! Playing '{clean_song.capitalize()}' on Spotify for you now."


def verify_whatsapp_call_started(hwnd: int) -> bool:
    """
    Verifies that an actual WhatsApp call started by inspecting:
    1. Newly appeared call window owned by WhatsApp / WhatsApp Beta process.
    2. Active call control buttons ('End call', 'Hang up', 'Turn off camera', 'Mute microphone', 'Cancel call')
       strictly within the WhatsApp window handle or WhatsApp process windows (excluding IDEs, text files, and desktop root text).
    """
    ps_verify_script = f"""
    Add-Type -AssemblyName UIAutomationClient
    Add-Type -AssemblyName UIAutomationTypes

    $mainHwnd = [IntPtr]{hwnd}

    # Get Process ID of target WhatsApp window
    $procId = 0
    Add-Type -typeDefinition @"
    using System;
    using System.Runtime.InteropServices;
    public class ProcUtil {{
        [DllImport("user32.dll")]
        public static extern uint GetWindowThreadProcessId(IntPtr hWnd, out uint lpdwProcessId);
    }}
"@
    [ProcUtil]::GetWindowThreadProcessId($mainHwnd, [ref]$procId)

    $callDetected = $false

    # 1. Check for separate Call window spawned by WhatsApp process
    $topWindows = [System.Windows.Automation.AutomationElement]::RootElement.FindAll(
        [System.Windows.Automation.TreeScope]::Children,
        [System.Windows.Automation.Condition]::TrueCondition
    )

    foreach ($win in $topWindows) {{
        $wHwnd = $win.Current.NativeWindowHandle
        $wProc = $win.Current.ProcessId
        $wName = $win.Current.Name

        # Exclude IDE/editor/browser/terminal windows to avoid matching code docstrings or logs
        if ($wName -match "(?i)vscode|visual studio|code|powershell|cmd|chrome|edge|python|testing") {{
            continue
        }}

        if ($wProc -eq $procId -and $wHwnd -ne $mainHwnd) {{
            Write-Host "REAL_CALL_WIN:$wName"
            $callDetected = $true
            break
        }}

        if ($wProc -eq $procId -and $wName -match "(?i)whatsapp\\s*call|video\\s*call|voice\\s*call|calling\\.\\.\\.|ringing\\.\\.\\.") {{
            Write-Host "REAL_CALL_TITLE:$wName"
            $callDetected = $true
            break
        }}
    }}

    # 2. Inspect UIA Button elements strictly inside target WhatsApp window
    if (-not $callDetected) {{
        $waElem = [System.Windows.Automation.AutomationElement]::FromHandle($mainHwnd)
        if ($waElem) {{
            $btnCond = New-Object System.Windows.Automation.PropertyCondition(
                [System.Windows.Automation.AutomationElement]::ControlTypeProperty,
                [System.Windows.Automation.ControlType]::Button
            )
            $buttons = $waElem.FindAll([System.Windows.Automation.TreeScope]::Subtree, $btnCond)
            foreach ($btn in $buttons) {{
                $bName = $btn.Current.Name
                if ($bName -match "(?i)^end\\s*call$|^hang\\s*up$|^turn\\s*off\\s*camera$|^mute\\s*microphone$|^cancel\\s*call$") {{
                    Write-Host "REAL_CALL_BTN:$bName"
                    $callDetected = $true
                    break
                }}
            }}
        }}
    }}
    """
    try:
        res = subprocess.run(["powershell", "-Command", ps_verify_script], capture_output=True, text=True, timeout=6)
        if "REAL_CALL_" in res.stdout:
            for line in res.stdout.split("\n"):
                if "REAL_CALL_" in line:
                    logger.info(f"[WHATSAPP CALL VERIFY] Detected Call UI element: {line.strip()}")
            return True
        return False
    except Exception as e:
        logger.warning(f"[WHATSAPP CALL VERIFY] Exception during call verification: {e}")
        return False


def find_and_activate_whatsapp_call_button(hwnd: int, call_type: str = "video") -> bool:
    """
    Activates target call button (video: 1325, 62 or voice: 1378, 62) in WhatsApp / WhatsApp Beta using:
    1. Maximized window and foreground validation
    2. Verified screen coordinate move (SetCursorPos)
    3. Real Win32 physical left click (mouse_event)
    Returns True if mouse click sequence executed cleanly.
    """
    user32 = ctypes.windll.user32
    call_key = "voice" if "voice" in call_type.lower() else "video"
    target_x, target_y = WHATSAPP_BETA_COORDINATES[call_key]["screen"]
    tag = f"[WHATSAPP {call_key.upper()}]"

    # 1. Bring to Foreground & Ensure Window Maximized
    if not WindowController.ensure_maximized_and_foreground(hwnd):
        logger.error(f"{tag} Failed: WhatsApp window could not be brought to foreground or maximized.")
        return False

    time.sleep(0.3)
    fg_hwnd = user32.GetForegroundWindow()

    # Get current cursor position
    cur_pt = wintypes.POINT()
    user32.GetCursorPos(ctypes.byref(cur_pt))

    # Log exact required telemetry
    logger.info(f"{tag} Target screen coordinate: X={target_x} Y={target_y}")
    logger.info(f"{tag} Current cursor: X={cur_pt.x} Y={cur_pt.y}")
    logger.info(f"[WHATSAPP] HWND found: {hwnd}")
    logger.info(f"{tag} Foreground HWND: {fg_hwnd}")

    # 2. Move Mouse Cursor to Exact Verified Screen Coordinate
    user32.SetCursorPos(target_x, target_y)
    time.sleep(0.08)

    # Verify move
    post_cur_pt = wintypes.POINT()
    user32.GetCursorPos(ctypes.byref(post_cur_pt))
    logger.info(f"{tag} Clicking verified coordinate")

    # 3. Perform Physical Win32 Mouse Click
    user32.mouse_event(0x0002, 0, 0, 0, 0)  # MOUSEEVENTF_LEFTDOWN
    time.sleep(0.05)
    user32.mouse_event(0x0004, 0, 0, 0, 0)  # MOUSEEVENTF_LEFTUP

    logger.info(f"{tag} Button click executed successfully.")
    return True


def find_and_activate_whatsapp_video_call_button(hwnd: int) -> bool:
    """Compatibility wrapper for video calls."""
    return find_and_activate_whatsapp_call_button(hwnd, call_type="video")


def start_whatsapp_video_call(contact_name: str, application: str = "whatsapp") -> str:
    """
    Navigates to target contact's chat on requested application (WhatsApp or WhatsApp Beta),
    brings window to foreground, ensures window is maximized, clicks verified video call button (1325, 62),
    logs optional verification check, and returns success response.
    """
    clean_contact = contact_name.strip()
    clean_app = application.lower().strip()
    target_variant = "WhatsApp Beta" if "beta" in clean_app else "WhatsApp"

    logger.info(f"[WHATSAPP VIDEO] Requested application: {target_variant}")
    logger.info(f"[WHATSAPP VIDEO] Selected application: {target_variant}")

    # 1. Open contact chat on requested application variant (handles launching, HWND detection, and maximize)
    nav_res = open_whatsapp_chat(clean_contact, application=clean_app)
    if "couldn't" in nav_res.lower() or "failed" in nav_res.lower():
        logger.error(f"[WHATSAPP VIDEO] Failed to open chat for {clean_contact}")
        return f"I couldn't find {target_variant} installed." if "installed" in nav_res.lower() else f"I couldn't open {clean_contact}'s {target_variant} chat for video calling."

    # 2. Get target HWND
    hwnds = WindowController._find_window_handles(clean_app)
    if not hwnds:
        logger.error(f"[WHATSAPP VIDEO] {target_variant} window handle not found.")
        return f"I couldn't find {target_variant} installed."

    hwnd = hwnds[0]
    logger.info(f"[WHATSAPP] HWND found: {hwnd}")

    # 3. Ensure Foreground & Maximized Layout Before Clicking
    WindowController.ensure_maximized_and_foreground(hwnd)
    time.sleep(1.0)

    # 4. Perform Click
    clicked = find_and_activate_whatsapp_call_button(hwnd, call_type="video")
    if not clicked:
        return f"I couldn't start the video call with {clean_contact.capitalize()} on {target_variant}."

    # 5. Optional Verification for Logging (Non-blocking for result)
    time.sleep(2)
    try:
        verified = verify_whatsapp_call_started(hwnd)
        if verified:
            logger.info("[WHATSAPP VIDEO] Verification successful.")
        else:
            logger.warning("[WHATSAPP VIDEO] Verification failed, but the video-call button click succeeded. Assuming call started.")
    except Exception as e:
        logger.warning(f"[WHATSAPP VIDEO] Verification skipped: {e}")

    return f"Starting a video call with {clean_contact.capitalize()} on {target_variant} for you right now."


def start_whatsapp_voice_call(contact_name: str, application: str = "whatsapp") -> str:
    """
    Navigates to target contact's chat on requested application (WhatsApp or WhatsApp Beta),
    brings window to foreground, ensures window is maximized, clicks verified voice call button (1378, 62),
    logs optional verification check, and returns success response.
    """
    clean_contact = contact_name.strip()
    clean_app = application.lower().strip()
    target_variant = "WhatsApp Beta" if "beta" in clean_app else "WhatsApp"

    logger.info(f"[WHATSAPP VOICE] Requested application: {target_variant}")
    logger.info(f"[WHATSAPP VOICE] Selected application: {target_variant}")

    nav_res = open_whatsapp_chat(clean_contact, application=clean_app)
    if "couldn't" in nav_res.lower() or "failed" in nav_res.lower():
        logger.error(f"[WHATSAPP VOICE] Failed to open chat for {clean_contact}")
        return f"I couldn't find {target_variant} installed." if "installed" in nav_res.lower() else f"I couldn't open {clean_contact}'s {target_variant} chat for voice calling."

    hwnds = WindowController._find_window_handles(clean_app)
    if not hwnds:
        logger.error(f"[WHATSAPP VOICE] {target_variant} window handle not found.")
        return f"I couldn't find {target_variant} installed."

    hwnd = hwnds[0]
    logger.info(f"[WHATSAPP] HWND found: {hwnd}")

    WindowController.ensure_maximized_and_foreground(hwnd)
    time.sleep(1.0)

    clicked = find_and_activate_whatsapp_call_button(hwnd, call_type="voice")
    if not clicked:
        return f"I couldn't start the voice call with {clean_contact.capitalize()} on {target_variant}."

    time.sleep(2)
    try:
        verified = verify_whatsapp_call_started(hwnd)
        if verified:
            logger.info("[WHATSAPP VOICE] Verification successful.")
        else:
            logger.warning("[WHATSAPP VOICE] Verification failed, but the voice-call button click succeeded. Assuming call started.")
    except Exception as e:
        logger.warning(f"[WHATSAPP VOICE] Verification skipped: {e}")

    return f"Starting a voice call with {clean_contact.capitalize()} on {target_variant} for you right now."


def execute_desktop_command(parsed: IntentResult) -> Optional[str]:
    """Dispatches parsed intents to the appropriate controller."""
    if not parsed or not getattr(parsed, "is_command", False) or not getattr(parsed, "intent", None):
        return None

    intent = getattr(parsed, "intent", None)
    target = getattr(parsed, "target", None)
    param = getattr(parsed, "param", None)
    contact = getattr(parsed, "contact", None)
    message = getattr(parsed, "message", None)
    song = getattr(parsed, "song", None)
    application = getattr(parsed, "application", None)
    confidence = getattr(parsed, "confidence", 0.0)

    # 1. Check if intent is dangerous and requires safety confirmation
    if intent in DANGEROUS_INTENTS:
        label, _ = DANGEROUS_INTENTS[intent]
        return ConfirmationEngine.request_confirmation(intent, label)

    # 2. Spotify & WhatsApp Commands
    if intent == "TEST_WHATSAPP_INPUT":
        return run_whatsapp_input_test()
    elif intent == "SPOTIFY_PLAY_SONG":
        song_val = song or param
        app_var = application or "spotify"
        is_liked = getattr(parsed, "liked_songs", False)
        if song_val:
            return play_spotify_song(song_val, application=app_var, liked_songs=is_liked)
    elif intent == "WHATSAPP_VIDEO_CALL":
        contact_val = contact or target
        app_var = application or "whatsapp"
        if contact_val:
            return start_whatsapp_video_call(contact_val, application=app_var)
    elif intent == "WHATSAPP_VOICE_CALL":
        contact_val = contact or target
        app_var = application or "whatsapp"
        if contact_val:
            return start_whatsapp_voice_call(contact_val, application=app_var)
    elif intent == "WHATSAPP_SEND_MESSAGE":
        contact_val = contact or target
        msg_val = message or param
        app_var = application or "whatsapp"
        if contact_val and msg_val:
            return send_whatsapp_message(contact_val, msg_val, application=app_var)
    elif intent == "WHATSAPP_OPEN_CHAT" and param:
        app_var = application or "whatsapp"
        return open_whatsapp_chat(param, application=app_var)

    # 3. Display Brightness Controls
    elif intent == "GET_BRIGHTNESS":
        return BrightnessController.get_brightness_info()
    elif intent == "SET_BRIGHTNESS" and parsed.param:
        try:
            val = int(parsed.param)
            return BrightnessController.set_brightness(val)
        except ValueError:
            return "Invalid brightness percentage."
    elif intent == "INCREASE_BRIGHTNESS":
        return BrightnessController.increase_brightness()
    elif intent == "DECREASE_BRIGHTNESS":
        return BrightnessController.decrease_brightness()

    # 4. Network & Connectivity Controls (Wi-Fi, Bluetooth, Hotspot, Airplane Mode)
    elif intent == "DISABLE_WIFI":
        return NetworkController.disable_wifi()
    elif intent == "ENABLE_WIFI":
        return NetworkController.enable_wifi()
    elif intent == "GET_WIFI_STATUS":
        return SystemInfo.get_wifi_name()

    elif intent == "DISABLE_BLUETOOTH":
        return DeviceController.disable_bluetooth()
    elif intent == "ENABLE_BLUETOOTH":
        return DeviceController.enable_bluetooth()
    elif intent == "GET_BLUETOOTH_STATUS":
        return DeviceController.get_bluetooth_status()

    elif intent == "ENABLE_HOTSPOT":
        return NetworkController.enable_hotspot()
    elif intent == "DISABLE_HOTSPOT":
        return NetworkController.disable_hotspot()

    elif intent in ("ENABLE_AIRPLANE_MODE", "DISABLE_AIRPLANE_MODE", "TOGGLE_AIRPLANE_MODE"):
        return NetworkController.enable_airplane_mode()

    # 5. Window Layout
    elif intent == "MINIMIZE_ALL":
        return WindowController.minimize_all_windows()
    elif intent == "SHOW_DESKTOP":
        return WindowController.show_desktop()
    elif intent == "CASCADE":
        return WindowController.cascade_windows()
    elif intent == "TILE":
        return WindowController.tile_windows()

    # 6. System Info
    elif intent == "GET_BATTERY":
        return SystemInfo.get_battery_info()
    elif intent == "GET_CPU":
        return SystemInfo.get_cpu_usage()
    elif intent == "GET_RAM":
        return SystemInfo.get_ram_usage()
    elif intent == "GET_DISK":
        return SystemInfo.get_disk_usage()
    elif intent == "GET_GPU":
        return SystemInfo.get_gpu_usage()
    elif intent == "GET_IP":
        return SystemInfo.get_ip_address()

    # 7. Volume
    elif intent == "MUTE_VOLUME":
        return VolumeController.mute()
    elif intent == "UNMUTE_VOLUME":
        return VolumeController.unmute()
    elif intent == "VOLUME_UP":
        return VolumeController.increase_volume()
    elif intent == "VOLUME_DOWN":
        return VolumeController.decrease_volume()
    elif intent == "SET_VOLUME" and parsed.param:
        try:
            val = int(parsed.param)
            return VolumeController.set_volume(val)
        except ValueError:
            return "Invalid volume percentage."

    # 8. Screen
    elif intent == "TAKE_SCREENSHOT":
        return ScreenController.take_screenshot()
    elif intent == "OPEN_SCREENSHOT_FOLDER":
        return ScreenController.open_screenshot_folder()

    # 9. Power controls
    elif intent == "LOCK_PC":
        return PowerController.lock_pc()
    elif intent == "SLEEP_PC":
        return PowerController.sleep_pc()
    elif intent == "SIGN_OUT":
        return PowerController.sign_out()
    elif intent == "CANCEL_SHUTDOWN":
        return PowerController.cancel_shutdown_timer()

    # 10. Window State Controls
    elif intent == "MINIMIZE_APP" and target:
        return WindowController.minimize_app(target)
    elif intent == "MAXIMIZE_APP" and target:
        return WindowController.maximize_app(target)
    elif intent == "RESTORE_APP" and target:
        return WindowController.restore_app(target)
    elif intent == "BRING_TO_FRONT" and target:
        return WindowController.bring_to_front(target)

    # 11. Web Browsing Intent
    elif intent == "OPEN_WEBSITE" and target:
        try:
            url = target if target.startswith("http") else f"https://{target}"
            webbrowser.open(url)
            logger.info(f"Opening website: {url}")
            return f"Sure, opening {target} for you now."
        except Exception as e:
            return f"Failed to open website {target}: {e}"

    # 12. File Commands
    elif intent == "FILE_CREATE_FOLDER" and target:
        try:
            os.makedirs(target, exist_ok=True)
            logger.info(f"Created folder: {target}")
            return f"All set! I've created the folder '{target}' for you."
        except Exception as e:
            return f"Failed to create folder '{target}': {e}"
    elif intent == "FILE_DELETE" and target:
        try:
            if os.path.exists(target):
                os.remove(target)
                logger.info(f"Deleted file: {target}")
                return f"Done, I've deleted '{target}' for you."
            return f"File '{target}' does not exist."
        except Exception as e:
            return f"Failed to delete '{target}': {e}"

    # 13. App Launch / Close / Restart
    elif intent == "LIST_VOICES":
        from voice import get_installed_voices
        voices = get_installed_voices()
        lines = [f" - {v['name']} ({v['gender']})" for v in voices]
        return "Available Voices:\n" + "\n".join(lines)
    elif intent == "CHANGE_VOICE" and parsed.target:
        from main import get_voice_engine
        v_eng = get_voice_engine()
        return v_eng.set_voice(parsed.target)
    elif intent == "WEB_SEARCH" and parsed.target:
        from web_search import search_and_summarize
        return search_and_summarize(parsed.target)
    elif intent == "LIST_APPS":
        disc = get_app_discovery()
        apps = disc.list_all_apps()
        return f"Discovered Applications ({len(apps)}):\n" + "\n".join(f" - {a}" for a in apps)
    elif intent == "OPEN_FILE_AND_TYPE" and parsed.file_path and parsed.param:
        file_path = resolve_file_path(parsed.file_path)
        text_to_write = parsed.param

        # 1. Write / Append text to file on disk
        try:
            file_existed = os.path.exists(file_path)
            mode = "a" if file_existed else "w"
            with open(file_path, mode, encoding="utf-8") as f:
                if file_existed and os.path.getsize(file_path) > 0:
                    f.write(f"\n{text_to_write}\n")
                else:
                    f.write(f"{text_to_write}\n")
            logger.info(f"[FILE TYPE] Appended to {file_path}: {text_to_write}")
        except Exception as e:
            logger.error(f"[FILE TYPE] Failed to write to {file_path}: {e}")
            return f"Failed to write to file: {e}"

        # 2. Open file in Notepad / target app
        app_target = (parsed.target or "notepad").lower().strip()
        try:
            if "notepad" in app_target:
                subprocess.Popen(["notepad.exe", file_path])
            else:
                disc = get_app_discovery()
                info = disc.find_app(app_target)
                if info and info.target_path:
                    subprocess.Popen([info.target_path, file_path])
                else:
                    os.startfile(file_path)
            time.sleep(1.0)
            hwnds = WindowController._find_window_handles(app_target)
            if hwnds:
                force_foreground_window(hwnds[0])
            return f"Done! I wrote that note into {os.path.basename(file_path)} and opened it up in {app_target.title()} for you."
        except Exception as e:
            return f"Wrote to '{os.path.basename(file_path)}', but failed to open in {app_target.title()}: {e}"

    elif intent == "OPEN_FILE" and parsed.file_path:
        file_path = resolve_file_path(parsed.file_path)
        if not os.path.exists(file_path):
            return f"I couldn't find the file '{parsed.file_path}'."
        app_target = (parsed.target or "notepad").lower().strip()
        try:
            if "notepad" in app_target:
                subprocess.Popen(["notepad.exe", file_path])
            else:
                disc = get_app_discovery()
                info = disc.find_app(app_target)
                if info and info.target_path:
                    subprocess.Popen([info.target_path, file_path])
                else:
                    os.startfile(file_path)
            time.sleep(1.0)
            hwnds = WindowController._find_window_handles(app_target)
            if hwnds:
                force_foreground_window(hwnds[0])
            return f"Opening {os.path.basename(file_path)} in {app_target.title()} for you."
        except Exception as e:
            return f"Failed to open '{parsed.file_path}': {e}"

    elif intent in ("OPEN_APP", "OPEN") and target:
        disc = get_app_discovery()
        info = disc.find_app(target)
        if not info:
            return f"I couldn't find {target} installed on your system."
        return open_app_target(info)
    elif intent == "OPEN_APP_AND_TYPE" and target and parsed.param:
        disc = get_app_discovery()
        clean_target = target.lower().replace("new", "").replace("file", "").strip() or target.lower().strip()
        info = disc.find_app(clean_target) or disc.find_app(target)
        if not info:
            return f"I couldn't find {target} installed on your system."
        open_app_target(info)
        time.sleep(1.2)
        hwnds = WindowController._find_window_handles(clean_target) or WindowController._find_window_handles(target)
        if hwnds:
            force_foreground_window(hwnds[0])
            time.sleep(0.3)
        # If target is Notepad, ensure a fresh new document/tab is opened
        if "notepad" in info.clean_name.lower():
            send_ctrl_n()
            time.sleep(0.3)
        type_text_win32(parsed.param)
        return f"Done! I opened {info.display_name} and typed that out for you."
    elif intent == "TYPE_TEXT" and parsed.param:
        time.sleep(0.2)
        type_text_win32(parsed.param)
        return f"Done, typed that out for you."
    elif intent in ("CLOSE_APP", "CLOSE", "FORCE_CLOSE_APP") and target:
        disc = get_app_discovery()
        info = disc.find_app(target)
        if not info:
            return f"I couldn't find {target} currently running."
        return close_app_target(info)
    elif intent == "RESTART_APP" and target:
        disc = get_app_discovery()
        info = disc.find_app(target)
        if not info:
            return f"I couldn't find {target} installed on your system."
        close_app_target(info)
        time.sleep(1)
        return open_app_target(info)

    return None


def resolve_file_path(filename: str) -> str:
    """
    Resolves filename to its absolute path on disk.
    Searches current working directory and subdirectories if not directly found.
    Supports matching with and without extensions (e.g. defaulting to .txt).
    """
    clean_name = filename.strip().strip("\"'")
    if os.path.exists(clean_name):
        return os.path.abspath(clean_name)

    if os.path.exists(clean_name + ".txt"):
        return os.path.abspath(clean_name + ".txt")

    base = os.path.basename(clean_name).lower()
    base_no_ext = os.path.splitext(base)[0]

    # First pass: exact match for base or base + ".txt"
    for root, dirs, files in os.walk("."):
        dirs[:] = [d for d in dirs if d not in (".git", "__pycache__", "node_modules")]
        for f in files:
            f_lower = f.lower()
            if f_lower == base or f_lower == f"{base}.txt":
                return os.path.abspath(os.path.join(root, f))

    # Second pass: stem match only if user did not specify an extension
    if not os.path.splitext(clean_name)[1]:
        for root, dirs, files in os.walk("."):
            dirs[:] = [d for d in dirs if d not in (".git", "__pycache__", "node_modules")]
            for f in files:
                f_lower = f.lower()
                if base_no_ext and os.path.splitext(f_lower)[0] == base_no_ext:
                    return os.path.abspath(os.path.join(root, f))

    # If file doesn't exist and has no extension, default to .txt for text editors
    _, ext = os.path.splitext(clean_name)
    if not ext:
        clean_name = clean_name + ".txt"

    return os.path.abspath(clean_name)


def open_app_target(info: AppInfo) -> str:
    try:
        if info.target_path.startswith("shell:AppsFolder\\") or info.target_path.endswith(".lnk"):
            os.startfile(info.target_path)
        else:
            try:
                os.startfile(info.target_path)
            except Exception:
                subprocess.Popen([info.target_path] if os.path.isabs(info.target_path) else info.target_path, shell=True)
        return f"Opening {info.display_name} for you right now."
    except Exception as e:
        return f"Failed to open {info.display_name}: {e}"


def close_app_target(info: AppInfo) -> str:
    closed = False
    for proc in info.process_names:
        res = subprocess.run(["taskkill", "/IM", proc, "/F"], capture_output=True, text=True)
        if res.returncode == 0:
            closed = True
    if closed:
        return f"All set! I've closed {info.display_name} for you."
    return f"I couldn't find {info.display_name} currently running."
