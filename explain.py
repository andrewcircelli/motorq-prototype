"""The AI layer: the model explains results that logic.py already computed.

It never computes or changes a number. Whatever it writes is checked against the computed values.
"""
import os

from anthropic import Anthropic
from dotenv import load_dotenv

load_dotenv()

MODEL = "claude-sonnet-5-5"


def ask(prompt: str) -> str:
    client = Anthropic(api_key=os.environ["ANTHROPIC_API_KEY"])
    response = client.messages.create(
        model=MODEL,
        max_tokens=500,
        messages=[{"role": "user", "content": prompt}],
    )
    return response.content[0].text


if __name__ == "__main__":
    # Smoke test: uv run python explain.py
    print(ask("Reply with the single word: ready"))
