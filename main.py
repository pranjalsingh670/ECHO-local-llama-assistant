import os
import sys
import logging
from ai import chat

os.makedirs("logs", exist_ok=True)
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    handlers=[logging.StreamHandler(sys.stdout), logging.FileHandler("logs/system.log", encoding="utf-8")],
)


def main() -> None:
    print("ECHO - Local LLaMA Assistant")
    print("Type 'exit' to quit.\n")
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
        print(f"ECHO: {chat(user_input)}\n")


if __name__ == "__main__":
    main()
