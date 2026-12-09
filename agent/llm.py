"""xAI (Grok) API 呼び出し共通モジュール"""

from __future__ import annotations

import os
from typing import Any

from openai import OpenAI
from rich.console import Console

console = Console()


def get_client() -> OpenAI:
    api_key = os.getenv("XAI_API_KEY")
    if not api_key:
        raise ValueError("XAI_API_KEY が設定されていません。.env を確認してください。")

    base_url = os.getenv("XAI_BASE_URL", "https://api.x.ai/v1")
    return OpenAI(api_key=api_key, base_url=base_url)


def chat(
    system: str,
    user: str,
    model: str | None = None,
    temperature: float = 0.7,
) -> str:
    client = get_client()
    model = model or os.getenv("XAI_MODEL", "grok-4")

    response = client.chat.completions.create(
        model=model,
        messages=[
            {"role": "system", "content": system},
            {"role": "user", "content": user},
        ],
        temperature=temperature,
    )
    return response.choices[0].message.content or ""
