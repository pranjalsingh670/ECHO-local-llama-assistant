import json
import urllib.request
import urllib.error
from typing import List, Dict

# Ollama API settings
OLLAMA_API_URL = "http://localhost:11434/api/chat"
MODEL_NAME = "llama3.2:3b"

SYSTEM_PROMPT = (
    "You are ECHO, a warm, intelligent, and attentive personal AI assistant for Windows (reminiscent of Jarvis). "
    "You are conversing with the user via voice and text. "
    "Speak naturally, warmly, and conversationally, like a friendly, thoughtful human companion. "
    "Keep responses concise (usually 1-3 sentences) so they sound crisp, engaging, and pleasant to listen to when spoken aloud. "
    "Never sound robotic, bureaucratic, or repetitive. "
    "Use natural conversational acknowledgments and personality when answering questions or chatting."
)

MAX_HISTORY = 12
_conversation_history: List[Dict[str, str]] = []


def reset_chat() -> None:
    """Clears the conversational memory history."""
    global _conversation_history
    _conversation_history.clear()


def get_history_length() -> int:
    """Returns number of messages currently stored in conversational memory."""
    return len(_conversation_history)


def chat(message: str) -> str:
    """
    Sends a user message to the local Ollama server with multi-turn conversation memory
    and returns the assistant's response.

    Args:
        message (str): User prompt message.

    Returns:
        str: Assistant response text or error notification.
    """
    global _conversation_history
    _conversation_history.append({"role": "user", "content": message})

    # Prepare message payload with system prompt and recent history
    messages_payload = [{"role": "system", "content": SYSTEM_PROMPT}] + _conversation_history[-MAX_HISTORY:]

    payload = {
        "model": MODEL_NAME,
        "messages": messages_payload,
        "stream": False,
    }

    try:
        data = json.dumps(payload).encode("utf-8")
        req = urllib.request.Request(
            OLLAMA_API_URL,
            data=data,
            headers={"Content-Type": "application/json"},
            method="POST",
        )

        with urllib.request.urlopen(req, timeout=60) as response:
            if response.status == 200:
                result = json.loads(response.read().decode("utf-8"))
                reply = result.get("message", {}).get("content", "").strip()
                _conversation_history.append({"role": "assistant", "content": reply})
                return reply
            else:
                if _conversation_history:
                    _conversation_history.pop()
                return f"[Error: Ollama server returned HTTP status code {response.status}]"

    except urllib.error.URLError:
        if _conversation_history:
            _conversation_history.pop()
        return (
            "[Error: Could not connect to local Ollama server. "
            "Ensure Ollama is installed and running at http://localhost:11434.]"
        )
    except Exception as e:
        if _conversation_history:
            _conversation_history.pop()
        return f"[Error: Connection failed - {str(e)}]"
