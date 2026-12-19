import os
import sys
import logging
from ai import chat
from command_parser import CommandParser
from commands import initialize_app_discovery, execute_desktop_command, ConfirmationEngine

os.makedirs("logs", exist_ok=True)
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    handlers=[logging.StreamHandler(sys.stdout), logging.FileHandler("logs/system.log", encoding="utf-8")],
)


def main() -> None:
    print("==========================================")
    print("       ECHO - System Controller           ")
    print("==========================================")
    initialize_app_discovery()
    parser = CommandParser()
    while True:
        try:
            user_input = input("You: ").strip()
        except (KeyboardInterrupt, EOFError):
            print("\nGoodbye!")
            break
        if not user_input:
            continue
        if user_input.lower() == "exit":
            print("Goodbye!")
            break
        if ConfirmationEngine.pending_intent:
            resp = ConfirmationEngine.handle_response(user_input)
            if resp:
                print(f"ECHO: {resp}\n")
            continue
        parsed = parser.parse(user_input)
        if parsed.is_command:
            res = execute_desktop_command(parsed)
            if res:
                print(f"ECHO: {res}\n")
        else:
            print(f"ECHO: {chat(user_input)}\n")


if __name__ == "__main__":
    main()
