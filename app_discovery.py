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
