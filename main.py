"""
main.py - Entry point for ECHO Windows System Controller.

Configures file logging to logs/system.log, handles interactive CLI loop,
evaluates pending confirmation states, parses system control commands, and
falls back to local Ollama AI model.
"""

import os
import sys
import logging

# Ensure logs directory exists
os.makedirs("logs", exist_ok=True)

# Configure logging to console and logs/system.log
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S",
    handlers=[
        logging.StreamHandler(sys.stdout),
        logging.FileHandler("logs/system.log", encoding="utf-8"),
    ],
)

logger = logging.getLogger("ECHO.Main")

from ai import chat, reset_chat
from command_parser import CommandParser
from commands import initialize_app_discovery, execute_desktop_command, ConfirmationEngine

voice_engine = None


def get_voice_engine():
    """Lazily loads the local offline VoiceEngine on demand."""
    global voice_engine
    if voice_engine is None:
        from voice import VoiceEngine
        voice_engine = VoiceEngine()
    return voice_engine


def main() -> None:
    print("==========================================")
    print("       ECHO - System Controller           ")
    print("==========================================")

    # Initialize app discovery
    initialize_app_discovery()

    is_voice_mode = "--voice" in sys.argv or "-v" in sys.argv
    voice_output_enabled = "--speak" in sys.argv or is_voice_mode

    if is_voice_mode:
        print("[Voice Mode Enabled: ECHO will listen via microphone and speak responses]")
        get_voice_engine()

    print("Type 'exit' to quit (type 'voice' for continuous voice mode, 'text' for text mode).\n")

    parser = CommandParser()

    while True:
        user_input = ""
        should_speak = voice_output_enabled

        if is_voice_mode:
            v_engine = get_voice_engine()
            user_input = v_engine.listen()
            if not user_input:
                continue
            print(f"You (Voice): {user_input}")
            should_speak = True
        else:
            try:
                user_input = input("You: ").strip()
            except (KeyboardInterrupt, EOFError):
                print("\nGoodbye!")
                break

            if not user_input:
                continue

            # Switch to persistent voice mode
            if user_input.lower() in ("voice", "/voice", "listen", "voice mode"):
                is_voice_mode = True
                voice_output_enabled = True
                print("🎙️ Switched to Voice Mode. ECHO is now listening to your microphone.")
                print("   (Say or type 'text mode' anytime to switch back to typing)\n")
                v_engine = get_voice_engine()
                v_engine.speak("Voice mode activated. I am listening.")
                continue

        # Check for mode switch back to text
        if user_input.lower() in ("text mode", "text", "stop voice", "keyboard mode", "stop listening"):
            is_voice_mode = False
            print("⌨️ Switched to Text Mode. You can now type your commands.\n")
            if should_speak:
                get_voice_engine().speak("Switched to text mode.")
            continue

        if user_input.lower() in ("reset chat", "clear memory", "clear chat", "reset memory", "forget everything"):
            reset_chat()
            reset_msg = "I've cleared our conversation memory. What would you like to talk about or do next?"
            print(f"ECHO: {reset_msg}\n")
            if should_speak:
                get_voice_engine().speak(reset_msg)
            continue

        if user_input.lower() in ("exit", "quit", "bye", "goodbye"):
            farewell = "Goodbye! Have a wonderful day!"
            print(f"ECHO: {farewell}")
            if should_speak:
                get_voice_engine().speak(farewell)
            break

        logger.info(f"User Input: {user_input}")

        # Check pending confirmation state first
        if ConfirmationEngine.pending_intent:
            response_msg = ConfirmationEngine.handle_response(user_input)
            if response_msg:
                print(f"ECHO: {response_msg}\n")
                if should_speak:
                    get_voice_engine().speak(response_msg)
            continue

        # Parse input for system control command
        parsed_cmd = parser.parse(user_input)

        if parsed_cmd.is_command:
            result_msg = execute_desktop_command(parsed_cmd)
            if result_msg:
                print(f"ECHO: {result_msg}\n")
                if should_speak:
                    get_voice_engine().speak(result_msg)
        else:
            # Route to local Ollama AI backend
            ai_response = chat(user_input)
            print(f"ECHO: {ai_response}\n")
            if should_speak:
                get_voice_engine().speak(ai_response)


if __name__ == "__main__":
    main()
