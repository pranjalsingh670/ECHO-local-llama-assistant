"""
app_discovery.py - Dynamic Application Scanner & Registry Engine for ECHO.

Discovers Windows applications across:
- Start Menu shortcuts (User & All Users)
- Desktop shortcuts (User & Public)
- Program Files & LocalAppData executables
- PowerShell Get-StartApps UWP/Store Apps

Features:
- Name normalization (strips version numbers, bits, extra spaces)
- Alias generation & custom alias overrides
- Fuzzy matching & exact match priority (with WhatsApp vs WhatsApp Beta disambiguation)
- Caching in apps.json
"""

import os
import json
import re
import difflib
import logging
import subprocess
from dataclasses import dataclass, field
from typing import Dict, List, Optional

logger = logging.getLogger("ECHO.AppDiscovery")

CACHE_FILE = "apps.json"


@dataclass
class AppInfo:
    display_name: str
    target_path: str
    app_type: str  # 'executable', 'shortcut', 'startapp', 'cmd'
    clean_name: str
    aliases: List[str] = field(default_factory=list)
    process_names: List[str] = field(default_factory=list)

    def to_dict(self) -> dict:
        return {
            "display_name": self.display_name,
            "target_path": self.target_path,
            "app_type": self.app_type,
            "clean_name": self.clean_name,
            "aliases": self.aliases,
            "process_names": self.process_names,
        }

    @classmethod
    def from_dict(cls, data: dict) -> 'AppInfo':
        return cls(
            display_name=data["display_name"],
            target_path=data["target_path"],
            app_type=data["app_type"],
            clean_name=data["clean_name"],
            aliases=data.get("aliases", []),
            process_names=data.get("process_names", []),
        )


def normalize_name(name: str) -> str:
    """Normalizes application names for robust key matching."""
    text = name.lower()
    text = re.sub(r"\(64-bit\)|\(32-bit\)|\(x64\)|\(x86\)", "", text)
    text = re.sub(r"\bv?\d+(\.\d+)*\b", "", text)
    text = re.sub(r"[^\w\s]", " ", text)
    text = re.sub(r"\b(app|application)\b", "", text)
    text = re.sub(r"\s+", " ", text).strip()
    return text


class AppDiscovery:
    """Discovers, normalizes, caches, and indexes Windows desktop & UWP applications."""

    PRIMARY_ALIASES = {
        "google chrome": "chrome",
        "visual studio code": "vscode",
        "file explorer": "explorer",
        "command prompt": "cmd",
        "microsoft edge": "edge",
        "ms edge": "edge",
        "openai chatgpt": "chatgpt",
        "chat gpt": "chatgpt",
        "chatgpt desktop": "chatgpt",
        "whatsapp desktop": "whatsapp",
        "whatsapp beta desktop": "whatsapp beta",
        "cap cut": "capcut",
        "capcut desktop": "capcut",
        "capcut video editor": "capcut",
    }

    SYSTEM_UTILITIES = {
        "notepad": ("Notepad", "notepad.exe", ["notepad.exe"]),
        "calculator": ("Calculator", "calc.exe", ["calculator.exe", "calc.exe"]),
        "paint": ("Paint", "mspaint.exe", ["mspaint.exe"]),
        "explorer": ("File Explorer", "explorer.exe", ["explorer.exe"]),
        "cmd": ("Command Prompt", "cmd.exe", ["cmd.exe"]),
        "powershell": ("PowerShell", "powershell.exe", ["powershell.exe"]),
        "taskmgr": ("Task Manager", "taskmgr.exe", ["taskmgr.exe"]),
    }

    def __init__(self, force_rescan: bool = False) -> None:
        self.registry: Dict[str, AppInfo] = {}
        self.alias_map: Dict[str, str] = {}

        if not force_rescan and os.path.exists(CACHE_FILE):
            if self._load_cache():
                logger.info(f"Loaded {len(self.registry)} applications from cache ({CACHE_FILE}).")
                return

        logger.info("Rescanning system for installed applications...")
        self.scan_all()
        self._save_cache()
        logger.info(f"Discovered {len(self.registry)} applications.")

    def _load_cache(self) -> bool:
        try:
            with open(CACHE_FILE, "r", encoding="utf-8") as f:
                data = json.load(f)
                for key, app_dict in data.items():
                    app = AppInfo.from_dict(app_dict)
                    self.registry[key] = app
                    self.alias_map[app.clean_name] = key
                    for alias in app.aliases:
                        self.alias_map[alias] = key
            return True
        except Exception as e:
            logger.warning(f"Failed to load apps cache: {e}")
            return False

    def _save_cache(self) -> None:
        try:
            data = {k: v.to_dict() for k, v in self.registry.items()}
            with open(CACHE_FILE, "w", encoding="utf-8") as f:
                json.dump(data, f, indent=4)
        except Exception as e:
            logger.error(f"Failed to save apps cache: {e}")

    def _register_entry(self, display_name: str, target_path: str, app_type: str, process_names: Optional[List[str]] = None) -> None:
        clean = normalize_name(display_name)
        if not clean:
            return

        if process_names is None:
            basename = os.path.basename(target_path).lower()
            if basename.endswith(".exe"):
                process_names = [basename]
            else:
                clean_no_space = clean.replace(" ", "")
                process_names = [f"{clean_no_space}.exe", f"{clean}.exe"]

        if clean not in self.registry:
            app = AppInfo(
                display_name=display_name,
                target_path=target_path,
                app_type=app_type,
                clean_name=clean,
                process_names=process_names,
            )
            self.registry[clean] = app
            self.alias_map[clean] = clean
            no_space = clean.replace(" ", "")
            if no_space != clean:
                self.alias_map[no_space] = clean
        else:
            # Upgrade entry if current is startapp and new is shortcut or executable
            curr = self.registry[clean]
            if curr.app_type == "startapp" and app_type in ("shortcut", "executable"):
                curr.target_path = target_path
                curr.app_type = app_type
                if process_names:
                    curr.process_names = process_names

    def scan_all(self) -> None:
        logger.info("Scanning Windows applications across system locations...")

        # 1. System utilities
        for key, (display_name, cmd, procs) in self.SYSTEM_UTILITIES.items():
            self._register_entry(display_name, cmd, "cmd", procs)

        # 2. Get-StartApps UWP/Store Apps via PowerShell
        try:
            cmd = "Get-StartApps | Select-Object Name, AppID | ConvertTo-Json"
            res = subprocess.run(["powershell", "-Command", cmd], capture_output=True, text=True, timeout=5)
            if res.returncode == 0 and res.stdout.strip():
                items = json.loads(res.stdout)
                if isinstance(items, dict):
                    items = [items]
                for item in items:
                    name = item.get("Name")
                    appid = item.get("AppID")
                    if name and appid:
                        self._register_entry(name, f"shell:AppsFolder\\{appid}", "startapp")
        except Exception as e:
            logger.warning(f"Get-StartApps scan failed: {e}")

        # 3. Start Menu and Desktop shortcuts (.lnk)
        shortcut_dirs = [
            r"C:\ProgramData\Microsoft\Windows\Start Menu\Programs",
            os.path.expandvars(r"%APPDATA%\Microsoft\Windows\Start Menu\Programs"),
            os.path.expandvars(r"%PUBLIC%\Desktop"),
            os.path.expandvars(r"%USERPROFILE%\Desktop"),
        ]
        for sdir in shortcut_dirs:
            if os.path.exists(sdir):
                for root, _, files in os.walk(sdir):
                    for f in files:
                        if f.lower().endswith(".lnk"):
                            raw_name = f[:-4]
                            self._register_entry(raw_name, os.path.join(root, f), "shortcut")

        # 4. Program Files & LocalAppData executables (.exe)
        program_dirs = [
            r"C:\Program Files",
            r"C:\Program Files (x86)",
            os.path.expandvars(r"%LOCALAPPDATA%\Programs"),
            os.path.expandvars(r"%LOCALAPPDATA%"),
        ]
        for pdir in program_dirs:
            if os.path.exists(pdir):
                for root, dirs, files in os.walk(pdir):
                    depth = root.count(os.sep) - pdir.count(os.sep)
                    if depth >= 2:
                        dirs.clear()
                    for f in files:
                        if f.lower().endswith(".exe"):
                            raw_name = f[:-4]
                            if not any(bad in raw_name.lower() for bad in ["unins", "update", "helper", "crash", "reporter"]):
                                self._register_entry(raw_name, os.path.join(root, f), "executable")

        # Re-register primary alias overrides
        for alias, main_key in self.PRIMARY_ALIASES.items():
            if main_key in self.registry:
                self.alias_map[alias] = main_key

    def _targeted_search(self, query: str) -> Optional[AppInfo]:
        """
        Fast on-demand targeted lookup for apps that might have been installed
        recently or not indexed in the initial cache.
        """
        clean = normalize_name(query)
        if not clean:
            return None

        query_pattern = clean.replace(" ", "")

        # 1. Search Start Menu & Desktop for matching .lnk shortcuts
        shortcut_dirs = [
            r"C:\ProgramData\Microsoft\Windows\Start Menu\Programs",
            os.path.expandvars(r"%APPDATA%\Microsoft\Windows\Start Menu\Programs"),
            os.path.expandvars(r"%PUBLIC%\Desktop"),
            os.path.expandvars(r"%USERPROFILE%\Desktop"),
        ]
        for sdir in shortcut_dirs:
            if os.path.exists(sdir):
                for root, _, files in os.walk(sdir):
                    for f in files:
                        if f.lower().endswith(".lnk"):
                            raw = f[:-4]
                            raw_norm = normalize_name(raw).replace(" ", "")
                            if query_pattern in raw_norm:
                                self._register_entry(raw, os.path.join(root, f), "shortcut")
                                if clean in self.registry:
                                    return self.registry[clean]
                                if raw_norm in self.registry:
                                    return self.registry[raw_norm]

        # 2. Search %LOCALAPPDATA% specifically for this app
        local_app_data = os.path.expandvars(r"%LOCALAPPDATA%")
        if os.path.exists(local_app_data):
            for entry in os.scandir(local_app_data):
                if entry.is_dir() and query_pattern in entry.name.lower().replace(" ", ""):
                    for root, dirs, files in os.walk(entry.path):
                        depth = root.count(os.sep) - entry.path.count(os.sep)
                        if depth >= 3:
                            dirs.clear()
                        for f in files:
                            if f.lower().endswith(".exe"):
                                f_clean = f[:-4].lower().replace(" ", "")
                                if query_pattern in f_clean and not any(bad in f_clean for bad in ["unins", "update", "helper", "crash", "reporter"]):
                                    self._register_entry(f[:-4], os.path.join(root, f), "executable")
                                    if clean in self.registry:
                                        return self.registry[clean]
                                    for k, v in self.registry.items():
                                        if query_pattern in k.replace(" ", ""):
                                            return v

        # 3. Targeted Get-StartApps lookup
        try:
            ps_cmd = f'Get-StartApps | Where-Object {{ $_.Name -like "*{clean}*" }} | Select-Object Name, AppID | ConvertTo-Json'
            res = subprocess.run(["powershell", "-Command", ps_cmd], capture_output=True, text=True, timeout=5)
            if res.returncode == 0 and res.stdout.strip():
                items = json.loads(res.stdout)
                if isinstance(items, dict):
                    items = [items]
                for item in items:
                    name = item.get("Name")
                    appid = item.get("AppID")
                    if name and appid:
                        self._register_entry(name, f"shell:AppsFolder\\{appid}", "startapp")
                        if clean in self.registry:
                            return self.registry[clean]
                        for k, v in self.registry.items():
                            if query_pattern in k.replace(" ", ""):
                                return v
        except Exception as e:
            logger.warning(f"Targeted Get-StartApps failed: {e}")

        return None

    def find_app(self, query: str) -> Optional[AppInfo]:
        """
        Looks up an application given a raw query string.
        Supports exact match, alias resolution, substring, word boundary, fuzzy matching,
        and automatic on-demand targeted filesystem search fallback.
        """
        if not query:
            return None

        clean = normalize_name(query)
        if not clean:
            return None

        # 1. Alias map direct lookup
        if clean in self.alias_map:
            return self.registry[self.alias_map[clean]]

        # 2. Registry key exact match
        if clean in self.registry:
            return self.registry[clean]

        # 3. Explicit WhatsApp vs WhatsApp Beta Disambiguation
        if "whatsapp" in clean:
            if "beta" in clean:
                for k, v in self.registry.items():
                    if "whatsapp" in k and "beta" in k:
                        return v
                for v in self.registry.values():
                    name_lower = v.display_name.lower()
                    path_lower = v.target_path.lower()
                    if "whatsapp" in name_lower and "beta" in name_lower:
                        return v
                    if "whatsapp" in path_lower and "beta" in path_lower:
                        return v
                logger.info("[APP DISCOVERY] WhatsApp Beta requested but not installed.")
                return None
            else:
                for k, v in self.registry.items():
                    if "whatsapp" in k and "beta" not in k:
                        if "beta" not in v.display_name.lower() and "beta" not in v.target_path.lower():
                            return v
                for v in self.registry.values():
                    name_lower = v.display_name.lower()
                    path_lower = v.target_path.lower()
                    if "whatsapp" in name_lower and "beta" not in name_lower and "beta" not in path_lower:
                        return v
                    if "whatsapp" in path_lower and "beta" not in path_lower:
                        return v
                logger.info("[APP DISCOVERY] Normal WhatsApp requested but not installed.")
                return None

        # 4. Fuzzy matching fallback
        all_candidates = list(self.alias_map.keys()) + list(self.registry.keys())
        matches = difflib.get_close_matches(clean, all_candidates, n=1, cutoff=0.75)
        if matches:
            matched_key = self.alias_map.get(matches[0], matches[0])
            if matched_key in self.registry:
                return self.registry[matched_key]

        # 5. Targeted on-demand search (for newly installed or unindexed apps)
        fallback_app = self._targeted_search(clean)
        if fallback_app:
            self._save_cache()
            return fallback_app

        return None

    def list_all_apps(self) -> List[str]:
        """Returns an alphabetically sorted list of unique application display names."""
        names = sorted({app.display_name for app in self.registry.values()})
        return names
