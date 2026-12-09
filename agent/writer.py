"""投稿文を生成するモジュール"""

from __future__ import annotations

from pathlib import Path
from typing import Any

from rich.console import Console

from agent.llm import chat

console = Console()
ROOT_DIR = Path(__file__).parent.parent
PROMPTS_DIR = ROOT_DIR / "prompts"


class Writer:
    def __init__(self, config: dict[str, Any]):
        self.config = config
        self.genre = config.get("genre", "AIエージェント")
        self.tone = config.get("tone", "opinionated")
        self.posting_cfg = config.get("posting", {})
        self.max_length = self.posting_cfg.get("max_length", 280)

    def _load_reference_context(self) -> str:
        """strategy.md と BOT_ROLE.md を参照文脈として読み込む（無ければ空）"""
        parts = []
        strategy_path = ROOT_DIR / "strategy.md"
        if strategy_path.exists():
            parts.append(
                "# 現在の戦略（strategy.md）\n"
                "以下の戦略に従ってください。特に「投稿構造の型」「計測指標の優先順位」"
                "「トーンとスタンス」を投稿文に反映すること。\n\n"
                + strategy_path.read_text(encoding="utf-8")
            )
        role_path = ROOT_DIR / "BOT_ROLE.md"
        if role_path.exists():
            parts.append(
                "# Bot役割定義（BOT_ROLE.md）\n"
                "以下の役割定義と「やってはいけないこと」を守ってください。\n\n"
                + role_path.read_text(encoding="utf-8")
            )
        return "\n\n---\n\n".join(parts)

    def write(self, summary: str) -> str:
        prompt_template = (PROMPTS_DIR / "write_post.txt").read_text(encoding="utf-8")
        system = (
            prompt_template
            .replace("{{genre}}", self.genre)
            .replace("{{max_length}}", str(self.max_length))
        )

        # 戦略・役割定義をシステムプロンプトへ取り込む（自己改善ループの反映点）
        reference = self._load_reference_context()
        if reference:
            system = system + "\n\n---\n\n" + reference

        user_content = f"リサーチ結果のまとめ:\n\n{summary}\n\n上記をもとに、意見強めの投稿文を1つ作成してください。"

        console.print("[cyan]✍️  投稿文を生成中...[/cyan]")
        post = chat(system=system, user=user_content, temperature=0.8)

        # ハッシュタグ追加（設定されている場合）
        if self.posting_cfg.get("add_hashtags"):
            hashtags = self.posting_cfg.get("hashtags", [])
            if hashtags and not any(h in post for h in hashtags):
                post = post.rstrip() + "\n\n" + " ".join(hashtags[:2])

        console.print("[green]✓ 投稿文生成完了[/green]")
        return post.strip()
