# ECHO - Local LLaMA Assistant

ECHO is a privacy-focused, offline-capable personal Windows desktop assistant powered by a local Ollama LLM (`llama3.2:3b`), Faster-Whisper speech recognition, Windows SAPI5 voice synthesis, and native Win32 system automation.

## Features

- **Local Conversational AI**: Multi-turn conversational memory backed by local Ollama (`llama3.2:3b`) with a warm, concise assistant persona.
- **Offline Voice Control**: Real-time microphone capture with Voice Activity Detection (`sounddevice` + `numpy`), offline transcription (`faster-whisper` `base.en`), and Windows SAPI5 voice switching (`David`, `Zira`, etc.).
- **Headless Web Search**: Background Wikipedia & DuckDuckGo REST summarization without opening browser windows.
- **Windows System & Hardware Control**: Adjust volume, brightness, Wi-Fi, Bluetooth, Mobile Hotspot, power states, window layouts, screenshots, and Recycle Bin.
- **Dynamic Application Discovery**: Indexes Start Menu, Desktop, `Program Files`, `%LOCALAPPDATA%`, and UWP Store apps (`Get-StartApps`) with on-demand fallback search and variant disambiguation (e.g., WhatsApp vs. WhatsApp Beta).
- **App Automation**: WhatsApp messaging/voice/video calls, Spotify song & Liked Songs playback, and file/Notepad automation.

## Quick Start

1. Ensure [Ollama](https://ollama.com/) is installed and running with `llama3.2:3b`:
   ```powershell
   ollama pull llama3.2:3b
   ```
2. Create a virtual environment and install dependencies:
   ```powershell
   python -m venv .venv
   .venv\Scripts\activate
   pip install -r requirements.txt
   ```
3. Run ECHO:
   ```powershell
   python main.py
   # Or launch directly in continuous voice mode:
   python main.py --voice
   ```
