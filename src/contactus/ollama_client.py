from __future__ import annotations

import json
from typing import Any

import httpx

from contactus.config import Settings


class OllamaClient:
    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        self.base = settings.ollama_host.rstrip("/")

    def chat_json(
        self,
        system: str,
        user: str,
        *,
        temperature: float = 0.1,
    ) -> dict[str, Any]:
        payload = {
            "model": self.settings.ollama_model,
            "messages": [
                {"role": "system", "content": system},
                {"role": "user", "content": user},
            ],
            "stream": False,
            "format": "json",
            "options": {"temperature": temperature},
        }
        with httpx.Client(timeout=120.0) as client:
            response = client.post(f"{self.base}/api/chat", json=payload)
            response.raise_for_status()
            content = response.json()["message"]["content"]
        return json.loads(content)

    def embed(self, texts: list[str]) -> list[list[float]]:
        vectors: list[list[float]] = []
        with httpx.Client(timeout=120.0) as client:
            for text in texts:
                response = client.post(
                    f"{self.base}/api/embeddings",
                    json={"model": self.settings.ollama_embed_model, "prompt": text},
                )
                response.raise_for_status()
                vectors.append(response.json()["embedding"])
        return vectors

    def health(self) -> bool:
        try:
            with httpx.Client(timeout=5.0) as client:
                response = client.get(f"{self.base}/api/tags")
                if response.status_code != 200:
                    return False
                models = [m.get("name", "") for m in response.json().get("models", [])]
                target = self.settings.ollama_model
                return any(
                    m == target
                    or m.startswith(f"{target}:")
                    or m.split(":")[0] == target.split(":")[0]
                    for m in models
                )
        except httpx.HTTPError:
            return False
