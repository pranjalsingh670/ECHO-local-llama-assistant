import json
import urllib.request
import urllib.error

OLLAMA_API_URL = "http://localhost:11434/api/chat"
MODEL_NAME = "llama3.2:3b"
SYSTEM_PROMPT = "You are ECHO, a personal Windows desktop assistant. Always respond in English. Be concise and helpful."


def chat(message: str) -> str:
    """Sends a user message to the local Ollama server and returns the assistant's response."""
    payload = {
        "model": MODEL_NAME,
        "messages": [
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": message},
        ],
        "stream": False,
    }
    try:
        data = json.dumps(payload).encode("utf-8")
        req = urllib.request.Request(OLLAMA_API_URL, data=data, headers={"Content-Type": "application/json"}, method="POST")
        with urllib.request.urlopen(req, timeout=60) as response:
            if response.status == 200:
                result = json.loads(response.read().decode("utf-8"))
                return result.get("message", {}).get("content", "").strip()
            return f"[Error: Ollama server returned HTTP status code {response.status}]"
    except urllib.error.URLError:
        return "[Error: Could not connect to local Ollama server at http://localhost:11434.]"
    except Exception as e:
        return f"[Error: Connection failed - {str(e)}]"
