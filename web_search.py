"""
web_search.py - Headless Backend Internet Search & Summarization for ECHO.

Searches topics using Wikipedia and DuckDuckGo REST APIs completely headlessly in the background
(without opening any browser windows) and summarizes the information for voice output.
"""

import json
import re
import urllib.parse
import urllib.request
import logging
from typing import Optional

logger = logging.getLogger("ECHO.WebSearch")

HEADERS = {
    "User-Agent": "ECHO-Desktop-Assistant/1.0 (Windows NT 10.0; Win64; x64)"
}


def fetch_wikipedia_summary(topic: str) -> Optional[str]:
    """Fetches extract/summary from Wikipedia REST API."""
    clean_topic = topic.strip().strip("\"'")
    # 1. Direct page summary attempt
    try:
        url = f"https://en.wikipedia.org/api/rest_v1/page/summary/{urllib.parse.quote(clean_topic)}"
        req = urllib.request.Request(url, headers=HEADERS)
        with urllib.request.urlopen(req, timeout=5) as resp:
            data = json.loads(resp.read().decode("utf-8"))
            extract = data.get("extract")
            if extract and data.get("type") == "standard":
                return extract.strip()
    except Exception as e:
        logger.debug(f"[WIKI] Direct page query failed for '{clean_topic}': {e}")

    # 2. Search query fallback
    try:
        search_url = (
            f"https://en.wikipedia.org/w/api.php?action=query&list=search&"
            f"srsearch={urllib.parse.quote(clean_topic)}&format=json"
        )
        req = urllib.request.Request(search_url, headers=HEADERS)
        with urllib.request.urlopen(req, timeout=5) as resp:
            data = json.loads(resp.read().decode("utf-8"))
            results = data.get("query", {}).get("search", [])
            if results:
                best_title = results[0]["title"]
                summary_url = f"https://en.wikipedia.org/api/rest_v1/page/summary/{urllib.parse.quote(best_title)}"
                req_sum = urllib.request.Request(summary_url, headers=HEADERS)
                with urllib.request.urlopen(req_sum, timeout=5) as resp_sum:
                    sum_data = json.loads(resp_sum.read().decode("utf-8"))
                    extract = sum_data.get("extract")
                    if extract:
                        return extract.strip()
                # Snippet fallback
                snippet = results[0].get("snippet", "")
                clean_snippet = re.sub(r"<[^>]+>", "", snippet).strip()
                if clean_snippet:
                    return clean_snippet
    except Exception as e:
        logger.warning(f"[WIKI] Search fallback failed for '{clean_topic}': {e}")

    return None


def fetch_duckduckgo_summary(topic: str) -> Optional[str]:
    """Fetches abstract from DuckDuckGo Instant Answer API."""
    clean_topic = topic.strip().strip("\"'")
    try:
        url = f"https://api.duckduckgo.com/?q={urllib.parse.quote(clean_topic)}&format=json&no_html=1&skip_disambig=1"
        req = urllib.request.Request(url, headers=HEADERS)
        with urllib.request.urlopen(req, timeout=5) as resp:
            data = json.loads(resp.read().decode("utf-8"))
            abstract = data.get("AbstractText")
            if abstract:
                return abstract.strip()
    except Exception as e:
        logger.warning(f"[DDG] Query failed for '{clean_topic}': {e}")

    return None


def extract_key_sentences(text: str, max_sentences: int = 3) -> str:
    """Extracts the first few clean sentences suitable for voice speech."""
    # Split by sentence end markers (.!?)
    sentences = re.split(r"(?<=[.!?])\s+", text.strip())
    selected = sentences[:max_sentences]
    return " ".join(selected).strip()


def search_and_summarize(topic: str) -> str:
    """
    Searches the internet for information on `topic` headlessly in the background.
    Summarizes details using local Ollama (if running) or sentence truncation.
    """
    clean_topic = topic.strip().strip("\"'")
    print(f"🌐 Searching the internet in background for: '{clean_topic}'...")
    logger.info(f"[SEARCH] Querying internet for: {clean_topic}")

    # Fetch details from Wikipedia or DuckDuckGo
    raw_info = fetch_wikipedia_summary(clean_topic) or fetch_duckduckgo_summary(clean_topic)

    if not raw_info:
        logger.warning(f"[SEARCH] No online results found for '{clean_topic}', falling back to Ollama.")
        # Fallback to Ollama knowledge
        from ai import chat
        return chat(f"Explain what is {clean_topic} in 2 to 3 concise sentences.")

    # Summarize with local Ollama if available for natural voice speech
    try:
        from ai import chat
        prompt = (
            f"Here is factual web information about '{clean_topic}':\n"
            f"\"{raw_info}\"\n\n"
            f"Summarize this in 2 to 3 clear, conversational sentences suitable to be spoken aloud. "
            f"Do not include bullet points or headers."
        )
        ai_summary = chat(prompt)
        if ai_summary and not ai_summary.startswith("[Error"):
            return ai_summary.strip()
    except Exception as e:
        logger.debug(f"[SEARCH] Ollama summarization skipped: {e}")

    # Fallback to extracted key sentences
    return extract_key_sentences(raw_info, max_sentences=3)


if __name__ == "__main__":
    import sys
    test_q = sys.argv[1] if len(sys.argv) > 1 else "black holes"
    print(search_and_summarize(test_q))
