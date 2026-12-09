"""リサーチ結果をまとめるモジュール"""

from __future__ import annotations

from pathlib import Path
from typing import Any

from rich.console import Console

from agent.llm import chat

console = Console()
PROMPTS_DIR = Path(__file__).parent.parent / "prompts"


class Summarizer:
    def __init__(self, config: dict[str, Any]):
        self.config = config
        self.genre = config.get("genre", "AIエージェント")

    def summarize(self, posts: list[dict[str, Any]]) -> str:
        if not posts:
            return "有力な投稿が見つかりませんでした。"

        prompt_template = (PROMPTS_DIR / "summarize.txt").read_text(encoding="utf-8")
        system = prompt_template.replace("{{genre}}", self.genre)

        # 投稿をテキスト化
        posts_text = []
        for i, p in enumerate(posts[:25], 1):  # 多すぎるとコンテキストを圧迫するので上限
            posts_text.append(
                f"[{i}] @{p['author']} (♥{p['likes']})\n{p['text']}\n"
            )
        user_content = "以下が収集した投稿です:\n\n" + "\n".join(posts_text)

        console.print("[cyan]📝 まとめを作成中...[/cyan]")
        summary = chat(system=system, user=user_content, temperature=0.4)
        console.print("[green]✓ まとめ完了[/green]")
        return summary
