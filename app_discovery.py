import os
import re
from dataclasses import dataclass, field
from typing import List


@dataclass
class AppInfo:
    display_name: str
    target_path: str
    app_type: str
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
    def from_dict(cls, data: dict) -> "AppInfo":
        return cls(
            display_name=data["display_name"],
            target_path=data["target_path"],
            app_type=data["app_type"],
            clean_name=data["clean_name"],
            aliases=data.get("aliases", []),
            process_names=data.get("process_names", []),
        )


def normalize_name(name: str) -> str:
    text = name.lower()
    text = re.sub(r"\(64-bit\)|\(32-bit\)|\(x64\)|\(x86\)", "", text)
    text = re.sub(r"\bv?\d+(\.\d+)*\b", "", text)
    text = re.sub(r"[^\w\s]", " ", text)
    text = re.sub(r"\s+", " ", text).strip()
    return text

import json
import subprocess
from typing import Dict, Optional

CACHE_FILE = "apps.json"


class AppDiscovery:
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
            with open(CACHE_FILE, "r", encoding="utf-8") as f:
                for k, v in json.load(f).items():
                    app = AppInfo.from_dict(v)
                    self.registry[k] = app
                    self.alias_map[app.clean_name] = k
            return
        self.scan_all()
        with open(CACHE_FILE, "w", encoding="utf-8") as f:
            json.dump({k: v.to_dict() for k, v in self.registry.items()}, f, indent=4)

    def _register_entry(self, display_name: str, target_path: str, app_type: str, process_names: Optional[List[str]] = None) -> None:
        clean = normalize_name(display_name)
        if not clean:
            return
        if clean not in self.registry:
            self.registry[clean] = AppInfo(display_name=display_name, target_path=target_path, app_type=app_type, clean_name=clean, process_names=process_names or [f"{clean}.exe"])
            self.alias_map[clean] = clean

    def scan_all(self) -> None:
        for _, (display_name, cmd, procs) in self.SYSTEM_UTILITIES.items():
            self._register_entry(display_name, cmd, "cmd", procs)
        try:
            res = subprocess.run(["powershell", "-Command", "Get-StartApps | Select-Object Name, AppID | ConvertTo-Json"], capture_output=True, text=True, timeout=5)
            if res.returncode == 0 and res.stdout.strip():
                items = json.loads(res.stdout)
                if isinstance(items, dict):
                    items = [items]
                for item in items:
                    if item.get("Name") and item.get("AppID"):
                        self._register_entry(item["Name"], f"shell:AppsFolder\\{item['AppID']}", "startapp")
        except Exception:
            pass

import difflib


def _find_app_impl(self, query: str) -> Optional[AppInfo]:
    clean = normalize_name(query)
    if not clean:
        return None
    if clean in self.alias_map:
        return self.registry[self.alias_map[clean]]
    if clean in self.registry:
        return self.registry[clean]
    matches = difflib.get_close_matches(clean, list(self.alias_map.keys()) + list(self.registry.keys()), n=1, cutoff=0.75)
    if matches:
        key = self.alias_map.get(matches[0], matches[0])
        return self.registry.get(key)
    return None


AppDiscovery.find_app = _find_app_impl
AppDiscovery.list_all_apps = lambda self: sorted({app.display_name for app in self.registry.values()})
