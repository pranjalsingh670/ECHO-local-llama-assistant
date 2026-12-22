"""
whatsapp_coordinate_finder.py - Standalone WhatsApp & Spotify Coordinate Finder & Diagnostic Tool.

Accurately targets WhatsApp Beta and Spotify windows, tracks mouse position, validates cursor containment,
draws visual GDI markers at captured points, and outputs copy-pasteable Python coordinate dictionaries.

Does NOT click, move mouse, or modify any ECHO project files.
"""

import time
import os
import ctypes
import ctypes.wintypes
from ctypes import wintypes

user32 = ctypes.windll.user32
gdi32 = ctypes.windll.gdi32

# Win32 Virtual Key Codes
VK_V = 0x56  # V = WhatsApp Video
VK_A = 0x41  # A = WhatsApp Voice
VK_L = 0x4C  # L = Spotify Liked Songs
VK_S = 0x53  # S = Spotify Search
VK_F = 0x46  # F = Spotify First Song
VK_R = 0x52  # R = Refresh Windows
VK_Q = 0x51  # Q = Quit


def is_key_pressed(vk_code: int) -> bool:
    """Returns True if key is currently pressed down."""
    return bool(user32.GetAsyncKeyState(vk_code) & 0x8000)


def find_window_by_keyword(keyword: str) -> tuple[int, str]:
    """Enumerates open windows to find a top-level window matching keyword."""
    target_hwnd = 0
    target_title = ""

    WNDENUMPROC = ctypes.WINFUNCTYPE(ctypes.c_bool, ctypes.c_int, ctypes.c_int)

    def enum_windows_callback(hwnd, lparam):
        nonlocal target_hwnd, target_title
        if not user32.IsWindowVisible(hwnd):
            return True
        length = user32.GetWindowTextLengthW(hwnd)
        if length > 0:
            buf = ctypes.create_unicode_buffer(length + 1)
            user32.GetWindowTextW(hwnd, buf, length + 1)
            title = buf.value
            if keyword.lower() in title.lower():
                target_hwnd = hwnd
                target_title = title
                return False  # Stop enumeration
        return True

    cb = WNDENUMPROC(enum_windows_callback)
    user32.EnumWindows(cb, 0)
    return target_hwnd, target_title


def find_whatsapp_beta_window() -> tuple[int, str]:
    """Enumerates open windows to find WhatsApp Beta (or WhatsApp fallback)."""
    wa_hwnd, wa_title = find_window_by_keyword("whatsapp beta")
    if not wa_hwnd:
        wa_hwnd, wa_title = find_window_by_keyword("whatsapp")
    return wa_hwnd, wa_title


def find_spotify_window() -> tuple[int, str]:
    """Enumerates open windows to find Spotify Desktop."""
    return find_window_by_keyword("spotify")


def draw_visual_marker(screen_x: int, screen_y: int, duration_sec: float = 1.0) -> None:
    """Draws a temporary visual crosshair marker on screen over (screen_x, screen_y)."""
    try:
        hdc = user32.GetDC(0)  # Desktop Screen DC
        if not hdc:
            return

        red_pen = gdi32.CreatePen(0, 3, 0x0000FF)  # 3px Red Pen
        old_pen = gdi32.SelectObject(hdc, red_pen)

        start_time = time.time()
        while time.time() - start_time < duration_sec:
            # Draw Crosshair (+)
            gdi32.MoveToEx(hdc, screen_x - 15, screen_y, None)
            gdi32.LineTo(hdc, screen_x + 15, screen_y)
            gdi32.MoveToEx(hdc, screen_x, screen_y - 15, None)
            gdi32.LineTo(hdc, screen_x, screen_y + 15)

            # Draw Circle
            gdi32.Ellipse(hdc, screen_x - 10, screen_y - 10, screen_x + 10, screen_y + 10)
            time.sleep(0.05)

        gdi32.SelectObject(hdc, old_pen)
        gdi32.DeleteObject(red_pen)
        user32.ReleaseDC(0, hdc)
        user32.RedrawWindow(0, None, None, 0x0085)
    except Exception:
        pass


def get_relative_coords(target_hwnd: int, screen_x: int, screen_y: int):
    """Calculates client and window relative coordinates for a target HWND."""
    win_rect = wintypes.RECT()
    client_rect = wintypes.RECT()
    pt_origin = wintypes.POINT(0, 0)

    if target_hwnd and user32.IsWindow(target_hwnd):
        user32.GetWindowRect(target_hwnd, ctypes.byref(win_rect))
        user32.GetClientRect(target_hwnd, ctypes.byref(client_rect))
        user32.ClientToScreen(target_hwnd, ctypes.byref(pt_origin))

        win_rel_x = screen_x - win_rect.left
        win_rel_y = screen_y - win_rect.top
        cli_rel_x = screen_x - pt_origin.x
        cli_rel_y = screen_y - pt_origin.y
        is_inside = (win_rect.left <= screen_x <= win_rect.right) and (win_rect.top <= screen_y <= win_rect.bottom)
        return is_inside, (cli_rel_x, cli_rel_y), (win_rel_x, win_rel_y)

    return False, (0, 0), (0, 0)


def main():
    os.system("cls" if os.name == "nt" else "clear")
    print("==================================================")
    print(" WhatsApp + Spotify Coordinate Finder")
    print("==================================================")

    wa_hwnd, wa_title = find_whatsapp_beta_window()
    sp_hwnd, sp_title = find_spotify_window()

    if wa_hwnd:
        print(f"[+] WhatsApp Window : {wa_title} (HWND: {wa_hwnd})")
    else:
        print("[!] WhatsApp Window : Not Found")

    if sp_hwnd:
        print(f"[+] Spotify Window  : {sp_title} (HWND: {sp_hwnd})")
    else:
        print("[!] Spotify Window  : Not Found")

    print("\nInstructions:")
    print(" Move your mouse over the desired button.")
    print("\n Press:")
    print(" V = WhatsApp Video Call")
    print(" A = WhatsApp Voice Call")
    print(" L = Spotify Liked Songs")
    print(" S = Spotify Search Icon")
    print(" F = Spotify First Song")
    print(" R = Refresh Window Detection")
    print(" Q = Quit")
    print("==================================================\n")

    # WhatsApp Coordinates Storage
    wa_coords = {
        "video": None,
        "voice": None,
    }

    # Spotify Coordinates Storage
    spotify_coords = {
        "liked_songs": None,
        "search": None,
        "first_song": None,
    }

    v_pressed_last = False
    a_pressed_last = False
    l_pressed_last = False
    s_pressed_last = False
    f_pressed_last = False
    r_pressed_last = False

    while True:
        # Check Q (Quit)
        if is_key_pressed(VK_Q):
            break

        # Check R (Refresh windows)
        r_down = is_key_pressed(VK_R)
        if r_down and not r_pressed_last:
            wa_hwnd, wa_title = find_whatsapp_beta_window()
            sp_hwnd, sp_title = find_spotify_window()
            print("\n\n[REFRESH] Re-detected open windows:")
            print(f"  WhatsApp: {wa_title if wa_hwnd else 'Not Found'}")
            print(f"  Spotify : {sp_title if sp_hwnd else 'Not Found'}\n")
        r_pressed_last = r_down

        # Get Current Cursor Position
        cur_pt = wintypes.POINT()
        user32.GetCursorPos(ctypes.byref(cur_pt))
        screen_x, screen_y = cur_pt.x, cur_pt.y

        # Get Relative Coordinates for WhatsApp and Spotify
        wa_inside, wa_cli, wa_win = get_relative_coords(wa_hwnd, screen_x, screen_y)
        sp_inside, sp_cli, sp_win = get_relative_coords(sp_hwnd, screen_x, screen_y)

        # Status Bar
        fg_hwnd = user32.GetForegroundWindow()
        fg_len = user32.GetWindowTextLengthW(fg_hwnd)
        fg_title = "Unknown"
        if fg_len > 0:
            buf = ctypes.create_unicode_buffer(fg_len + 1)
            user32.GetWindowTextW(fg_hwnd, buf, fg_len + 1)
            fg_title = buf.value[:18]

        status_bar = (
            f"\rFG: {fg_title:<18} | "
            f"Screen: ({screen_x:<4}, {screen_y:<4}) | "
            f"WA Cli: ({wa_cli[0]:<4}, {wa_cli[1]:<4}) | "
            f"SP Cli: ({sp_cli[0]:<4}, {sp_cli[1]:<4}) | "
            f"[V/A/L/S/F/R/Q]"
        )
        print(status_bar, end="", flush=True)

        v_down = is_key_pressed(VK_V)
        a_down = is_key_pressed(VK_A)
        l_down = is_key_pressed(VK_L)
        s_down = is_key_pressed(VK_S)
        f_down = is_key_pressed(VK_F)

        # Handle V (WhatsApp Video Call)
        if v_down and not v_pressed_last:
            wa_coords["video"] = {
                "screen": (screen_x, screen_y),
                "client": wa_cli,
                "window": wa_win,
            }
            print("\n\n==================================================")
            print(" WHATSAPP VIDEO CALL CAPTURED")
            print("==================================================")
            print(f" Target Window     : {wa_title or 'WhatsApp'}")
            print(f" Screen Coordinate : X={screen_x} Y={screen_y}")
            print(f" Client Coordinate : X={wa_cli[0]} Y={wa_cli[1]}")
            print(f" Window Relative   : X={wa_win[0]} Y={wa_win[1]}")
            print("==================================================")
            draw_visual_marker(screen_x, screen_y)
            print(" Marker complete.\n")

        # Handle A (WhatsApp Voice Call)
        if a_down and not a_pressed_last:
            wa_coords["voice"] = {
                "screen": (screen_x, screen_y),
                "client": wa_cli,
                "window": wa_win,
            }
            print("\n\n==================================================")
            print(" WHATSAPP VOICE CALL CAPTURED")
            print("==================================================")
            print(f" Target Window     : {wa_title or 'WhatsApp'}")
            print(f" Screen Coordinate : X={screen_x} Y={screen_y}")
            print(f" Client Coordinate : X={wa_cli[0]} Y={wa_cli[1]}")
            print(f" Window Relative   : X={wa_win[0]} Y={wa_win[1]}")
            print("==================================================")
            draw_visual_marker(screen_x, screen_y)
            print(" Marker complete.\n")

        # Handle L (Spotify Liked Songs)
        if l_down and not l_pressed_last:
            spotify_coords["liked_songs"] = {
                "screen": (screen_x, screen_y),
                "client": sp_cli,
                "window": sp_win,
            }
            print("\n\n==================================================")
            print(" SPOTIFY LIKED SONGS CAPTURED")
            print("==================================================")
            print(f" Target Window     : {sp_title or 'Spotify'}")
            print(f" Screen Coordinate : X={screen_x} Y={screen_y}")
            print(f" Client Coordinate : X={sp_cli[0]} Y={sp_cli[1]}")
            print(f" Window Relative   : X={sp_win[0]} Y={sp_win[1]}")
            print("==================================================")
            draw_visual_marker(screen_x, screen_y)
            print(" Marker complete.\n")

        # Handle S (Spotify Search Icon)
        if s_down and not s_pressed_last:
            spotify_coords["search"] = {
                "screen": (screen_x, screen_y),
                "client": sp_cli,
                "window": sp_win,
            }
            print("\n\n==================================================")
            print(" SPOTIFY SEARCH ICON CAPTURED")
            print("==================================================")
            print(f" Target Window     : {sp_title or 'Spotify'}")
            print(f" Screen Coordinate : X={screen_x} Y={screen_y}")
            print(f" Client Coordinate : X={sp_cli[0]} Y={sp_cli[1]}")
            print(f" Window Relative   : X={sp_win[0]} Y={sp_win[1]}")
            print("==================================================")
            draw_visual_marker(screen_x, screen_y)
            print(" Marker complete.\n")

        # Handle F (Spotify First Song)
        if f_down and not f_pressed_last:
            spotify_coords["first_song"] = {
                "screen": (screen_x, screen_y),
                "client": sp_cli,
                "window": sp_win,
            }
            print("\n\n==================================================")
            print(" SPOTIFY FIRST SONG CAPTURED")
            print("==================================================")
            print(f" Target Window     : {sp_title or 'Spotify'}")
            print(f" Screen Coordinate : X={screen_x} Y={screen_y}")
            print(f" Client Coordinate : X={sp_cli[0]} Y={sp_cli[1]}")
            print(f" Window Relative   : X={sp_win[0]} Y={sp_win[1]}")
            print("==================================================")
            draw_visual_marker(screen_x, screen_y)
            print(" Marker complete.\n")

        v_pressed_last = v_down
        a_pressed_last = a_down
        l_pressed_last = l_down
        s_pressed_last = s_down
        f_pressed_last = f_down

        time.sleep(0.05)

    # Final Summary on Quit (Q)
    os.system("cls" if os.name == "nt" else "clear")
    print("==================================================")
    print(" COORDINATE RESULTS SUMMARY")
    print("==================================================")

    # Helper function to print Python dictionary string representation
    def fmt_dict(coords):
        if not coords:
            return '{"screen": (0, 0), "client": (0, 0), "window": (0, 0)}'
        return f'{{\n        "screen": {coords["screen"]},\n        "client": {coords["client"]},\n        "window": {coords["window"]},\n    }}'

    v_dict = fmt_dict(wa_coords["video"])
    a_dict = fmt_dict(wa_coords["voice"])

    l_dict = fmt_dict(spotify_coords["liked_songs"])
    s_dict = fmt_dict(spotify_coords["search"])
    f_dict = fmt_dict(spotify_coords["first_song"])

    dict_str = f"""
WHATSAPP_BETA_COORDINATES = {{
    "video": {v_dict},
    "voice": {a_dict},
}}

SPOTIFY_COORDINATES = {{
    "liked_songs": {l_dict},
    "search": {s_dict},
    "first_song": {f_dict},
}}
"""
    print(dict_str)
    print("==================================================")
    print(" Diagnostic Complete. Copy python dictionaries above.")
    print("==================================================")


if __name__ == "__main__":
    main()
