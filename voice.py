"""
voice.py - Offline Speech Recognition & Text-To-Speech for ECHO.

Uses:
- faster-whisper (Local, offline Whisper base.en model)
- sounddevice & numpy (Microphone capture with Voice Activity Detection)
- pyttsx3 (Offline Windows SAPI5 Speech Synthesis)
"""

import re
import time
import queue
import logging
import subprocess
import winreg
import numpy as np
import sounddevice as sd
import pyttsx3
from faster_whisper import WhisperModel

logger = logging.getLogger("ECHO.Voice")

SAMPLE_RATE = 16000  # Standard Whisper sample rate
CHANNELS = 1         # Mono input


def get_installed_voices() -> list:
    """Reads installed SAPI and OneCore voices directly from Windows Registry."""
    voices = []
    reg_paths = [
        r"SOFTWARE\Microsoft\Speech\Voices\Tokens",
        r"SOFTWARE\WOW6432Node\Microsoft\Speech\Voices\Tokens",
        r"SOFTWARE\Microsoft\Speech_OneCore\Voices\Tokens"
    ]
    seen = set()
    for subkey in reg_paths:
        try:
            with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, subkey) as key:
                count = winreg.QueryInfoKey(key)[0]
                for i in range(count):
                    token_name = winreg.EnumKey(key, i)
                    with winreg.OpenKey(key, token_name) as vkey:
                        try:
                            desc, _ = winreg.QueryValueEx(vkey, "")
                        except Exception:
                            desc = token_name
                        if desc not in seen:
                            seen.add(desc)
                            desc_lower = desc.lower()
                            gender = (
                                "Male" if any(m in desc_lower for m in ("david", "mark", "george", "ravi"))
                                else "Female" if any(f in desc_lower for f in ("zira", "hazel", "heera", "catherine", "susan"))
                                else "General"
                            )
                            voices.append({"name": desc, "token": token_name, "gender": gender})
        except Exception:
            pass

    if not voices:
        voices = [
            {"name": "Microsoft David Desktop - English (United States)", "token": "TTS_MS_EN-US_DAVID_11.0", "gender": "Male"},
            {"name": "Microsoft Zira Desktop - English (United States)", "token": "TTS_MS_EN-US_ZIRA_11.0", "gender": "Female"}
        ]
    return voices


class VoiceEngine:
    """Offline Speech Recognition (STT) and Speech Synthesis (TTS) Engine."""

    def __init__(self, model_size: str = "base.en"):
        logger.info(f"[VOICE] Loading offline Whisper ({model_size})...")
        print(f"Loading local offline Whisper ({model_size}) model...")
        self.model = WhisperModel(model_size, device="cpu", compute_type="int8")
        logger.info("[VOICE] Whisper model ready.")

        # Initialize native Windows SAPI5 voice engine (100% reliable)
        self.speaker = None
        self.tts = None
        self.current_voice_name = "Microsoft Zira Desktop"

        try:
            import win32com.client
            self.speaker = win32com.client.Dispatch("SAPI.SpVoice")
            self.speaker.Rate = 1  # Natural rate (-10 to 10)
            self.speaker.Volume = 100
            # Set default voice to Zira if available, otherwise first token
            self._apply_sapi_voice("zira")
            logger.info(f"[VOICE] Native SAPI voice initialized: {self.current_voice_name}")
        except Exception as e:
            logger.warning(f"[VOICE] Native SAPI init failed, falling back to pyttsx3: {e}")
            try:
                self.tts = pyttsx3.init()
                self.tts.setProperty("rate", 185)
                self.tts.setProperty("volume", 0.95)
            except Exception as pe:
                logger.error(f"[VOICE] pyttsx3 init failed: {pe}")

    def _apply_sapi_voice(self, name_query: str) -> bool:
        """Internal helper to set voice token in native SAPI."""
        if not self.speaker:
            return False
        try:
            import win32com.client
            cat = win32com.client.Dispatch("SAPI.SpObjectTokenCategory")
            cat.SetId(r"HKEY_LOCAL_MACHINE\SOFTWARE\Microsoft\Speech\Voices", False)
            for t in cat.EnumerateTokens():
                desc = t.GetDescription().lower()
                if name_query.lower() in desc:
                    self.speaker.Voice = t
                    self.current_voice_name = t.GetDescription()
                    return True
        except Exception as e:
            logger.debug(f"[VOICE] SAPI token selection failed: {e}")
        return False

    def list_voices(self) -> list:
        """Returns list of installed voice names."""
        installed = get_installed_voices()
        return [f"{v['name']} ({v['gender']})" for v in installed]

