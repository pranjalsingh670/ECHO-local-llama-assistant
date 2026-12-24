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

    def set_voice(self, voice_choice: str) -> str:
        """
        Switches between installed voices: 'male'/'david' or 'female'/'zira',
        or by partial name match.
        """
        choice = voice_choice.lower().strip()
        target_keyword = "david" if choice in ("male", "david", "man", "boy") else "zira" if choice in ("female", "zira", "woman", "girl") else choice

        # 1. Apply to native SAPI speaker
        if self.speaker and self._apply_sapi_voice(target_keyword):
            logger.info(f"[VOICE] Active voice switched to: {self.current_voice_name}")
            return f"Voice switched to {self.current_voice_name}."

        # 2. Fallback to pyttsx3 if active
        if self.tts:
            try:
                for v in self.tts.getProperty("voices"):
                    if target_keyword in v.name.lower():
                        self.tts.setProperty("voice", v.id)
                        self.current_voice_name = v.name
                        return f"Voice switched to {v.name}."
            except Exception as e:
                logger.debug(f"[VOICE] pyttsx3 voice change fallback: {e}")

        # Update registry label
        installed = get_installed_voices()
        for v in installed:
            if target_keyword in v["name"].lower():
                self.current_voice_name = v["name"]
                return f"Voice switched to {v['name']}."

        return f"Voice set to {voice_choice}."

    def set_rate(self, rate_val: int) -> str:
        """Sets the speaking rate."""
        if self.speaker:
            try:
                # Map 100-300 wpm to SAPI -5 to 5
                sapi_rate = int((rate_val - 185) / 25)
                self.speaker.Rate = max(-10, min(10, sapi_rate))
            except Exception:
                pass
        if self.tts:
            try:
                self.tts.setProperty("rate", max(100, min(300, int(rate_val))))
            except Exception:
                pass
        return f"Voice rate adjusted."

    def clean_text_for_speech(self, text: str) -> str:
        """Strips markdown, URLs, symbols, and caps length for audio speech."""
        if not text:
            return ""

        # Handle voice listings concisely
        if "Available Voices:" in text:
            return "Here are the available voices: Microsoft David, and Microsoft Zira."

        # Handle long app listings concisely
        if "Discovered Applications (" in text:
            return "Found your installed applications. You can view the complete list on the screen."

        # Remove markdown headers, bold, italics, backticks
        clean = re.sub(r"[\*#`_~]", "", text)
        # Remove URLs
        clean = re.sub(r"https?://\S+|www\.\S+", "", clean)
        # Collapse multiple spaces or newlines
        clean = re.sub(r"\s+", " ", clean).strip()

        # If text is extremely long (over 450 chars), speak the first 2-3 sentences and summarize
        if len(clean) > 450:
            sentences = re.split(r"(?<=[.!?])\s+", clean)
            concise = " ".join(sentences[:3]).strip()
            if len(concise) < 100 and len(sentences) > 3:
                concise = " ".join(sentences[:4]).strip()
            return concise

        return clean

    def speak(self, text: str) -> None:
        """Speaks the response aloud reliably without dropping audio."""
        clean = self.clean_text_for_speech(text)
        if not clean:
            return
        logger.info(f"[TTS] Speaking: {clean[:80]}...")

        # 1. Primary Engine: Direct native Windows SAPI (most reliable, synchronous)
        if self.speaker:
            try:
                # 0 = SVSFDefault (synchronous, finishes speaking completely)
                self.speaker.Speak(clean, 0)
                time.sleep(0.2)
                return
            except Exception as e:
                logger.warning(f"[TTS] SAPI direct speak failed, falling back: {e}")

        # 2. Secondary Engine: Fresh pyttsx3 invocation
        if self.tts:
            try:
                self.tts.say(clean)
                self.tts.runAndWait()
                time.sleep(0.2)
                return
            except Exception as e:
                logger.warning(f"[TTS] pyttsx3 say failed: {e}")

        # 3. Tertiary Fallback: PowerShell SAPI invocation
        try:
            escaped = clean.replace('"', '`"').replace("'", "''")
            cmd = f'$s = New-Object -ComObject SAPI.SpVoice; $s.Speak("{escaped}")'
            subprocess.run(["powershell", "-NoProfile", "-Command", cmd], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=15)
        except Exception as e:
            logger.error(f"[TTS] Final speech fallback failed: {e}")

    def record_audio_vad(
        self,
        max_wait_seconds: float = 8.0,
        silence_duration: float = 1.3,
        speech_threshold_multiplier: float = 2.2,
        min_speech_duration: float = 0.5
    ) -> np.ndarray:
        """
        Records audio from the default microphone using dynamic Voice Activity Detection (VAD).
        Waits for speech, records until user pauses (silence), and returns normalized float32 audio.
        """
        q = queue.Queue()

        def audio_callback(indata, frames, time_info, status):
            if status:
                logger.warning(f"[AUDIO] Stream status: {status}")
            q.put(indata.copy())

        # Frame duration: 50ms per chunk (800 samples at 16kHz)
        block_size = int(SAMPLE_RATE * 0.05)

        with sd.InputStream(samplerate=SAMPLE_RATE, channels=CHANNELS, dtype="float32",
                            blocksize=block_size, callback=audio_callback):

            # 1. Calibrate ambient background noise for 0.4 seconds
            ambient_samples = []
            calib_start = time.time()
            while time.time() - calib_start < 0.4:
                try:
                    chunk = q.get(timeout=0.1)
                    ambient_samples.append(np.sqrt(np.mean(chunk**2)))
                except queue.Empty:
                    pass

            avg_noise = np.mean(ambient_samples) if ambient_samples else 0.005
            speech_threshold = max(avg_noise * speech_threshold_multiplier, 0.012)
            logger.debug(f"[VAD] Ambient: {avg_noise:.4f}, Threshold: {speech_threshold:.4f}")

            print("🎙️ Listening... (Speak your command)")

            recorded_chunks = []
            has_spoken = False
            speech_start_time = 0.0
            last_speech_time = time.time()
            start_wait = time.time()

            while True:
                try:
                    chunk = q.get(timeout=0.2)
                except queue.Empty:
                    if not has_spoken and (time.time() - start_wait > max_wait_seconds):
                        print("⏳ Timeout: No speech detected.")
                        return np.array([], dtype=np.float32)
                    continue

                rms = np.sqrt(np.mean(chunk**2))

                if rms > speech_threshold:
                    if not has_spoken:
                        has_spoken = True
                        speech_start_time = time.time()
                        print("🔴 Recording...")
                    last_speech_time = time.time()
                    recorded_chunks.append(chunk)
                elif has_spoken:
                    # Still record buffer during pause
                    recorded_chunks.append(chunk)
                    # If silence exceeds duration after at least min_speech_duration
                    if (time.time() - last_speech_time > silence_duration) and \
                       (time.time() - speech_start_time >= min_speech_duration):
                        break
                elif not has_spoken and (time.time() - start_wait > max_wait_seconds):
                    print("⏳ Timeout: No speech detected.")
                    return np.array([], dtype=np.float32)

            if recorded_chunks:
                return np.concatenate(recorded_chunks, axis=0).flatten()
            return np.array([], dtype=np.float32)

    def transcribe(self, audio: np.ndarray) -> str:
        """Transcribes a raw float32 audio array using faster-whisper."""
        if audio is None or len(audio) < SAMPLE_RATE * 0.3:
            return ""

        print("⚡ Transcribing locally...")
        segments, _ = self.model.transcribe(
            audio,
            language="en",
            beam_size=5,
            vad_filter=True,
            vad_parameters=dict(min_silence_duration_ms=400)
        )
        text = " ".join(seg.text for seg in segments).strip()
        return text

    def listen(self) -> str:
        """Captures voice from microphone and returns recognized text."""
        audio = self.record_audio_vad()
        if len(audio) == 0:
            return ""
        text = self.transcribe(audio)
        if text:
            print(f"🗣️ You said: \"{text}\"")
        return text


if __name__ == "__main__":
    engine = VoiceEngine()
    engine.speak("ECHO voice engine initialized. Speak a test command.")
    recognized = engine.listen()
    if recognized:
        engine.speak(f"I heard you say: {recognized}")
    else:
        print("No voice input recognized.")
