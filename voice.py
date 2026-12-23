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



# VoiceEngine STT & TTS module
