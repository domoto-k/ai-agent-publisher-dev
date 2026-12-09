"""投稿処理を担当するモジュール"""

from __future__ import annotations

import json
import os
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import tweepy
from rich.console import Console
from rich.panel import Panel

console = Console()
DATA_DIR = Path(__file__).parent.parent / "data"
DRAFTS_DIR = DATA_DIR / "drafts"
HISTORY_DIR = DATA_DIR / "history"


class Poster:
    def __init__(self, config: dict[str, Any]):
        self.config = config
        self.posting_cfg = config.get("posting", {})
        self.safety = config.get("safety", {})

        DRAFTS_DIR.mkdir(parents=True, exist_ok=True)
        HISTORY_DIR.mkdir(parents=True, exist_ok=True)

        # 投稿用クライアント（OAuth 1.0a）
        api_key = os.getenv("X_API_KEY")
        api_secret = os.getenv("X_API_SECRET")
        access_token = os.getenv("X_ACCESS_TOKEN")
        access_secret = os.getenv("X_ACCESS_TOKEN_SECRET")

        if not all([api_key, api_secret, access_token, access_secret]):
            self.client = None
            console.print("[yellow]警告: X投稿用の認証情報が不足しています。下書き保存のみ可能です。[/yellow]")
        else:
            self.client = tweepy.Client(
                consumer_key=api_key,
                consumer_secret=api_secret,
                access_token=access_token,
                access_token_secret=access_secret,
                wait_on_rate_limit=True,
            )

    def save_draft(self, post_text: str, summary: str, posts: list[dict]) -> Path:
        """下書きを保存"""
        ts = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
        path = DRAFTS_DIR / f"draft_{ts}.json"

        data = {
            "created_at": ts,
            "genre": self.config.get("genre"),
            "post_text": post_text,
            "summary": summary,
            "source_count": len(posts),
            "sources": [
                {"author": p["author"], "likes": p["likes"], "text": p["text"][:120]}
                for p in posts[:10]
            ],
        }
        path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
        console.print(f"[green]✓ 下書きを保存しました: {path}[/green]")
        return path

    def show_draft(self, post_text: str) -> None:
        console.print(Panel(post_text, title="生成された投稿文", border_style="cyan"))

    def post(self, post_text: str, mode: str = "unknown") -> bool:
        """実際に投稿する"""
        if self.client is None:
            console.print("[red]投稿用の認証情報がありません。投稿をスキップします。[/red]")
            return False

        try:
            response = self.client.create_tweet(text=post_text)
            tweet_id = response.data["id"]
            console.print(f"[bold green]✓ 投稿成功！ ID: {tweet_id}[/bold green]")

            # 履歴に残す（analyzer が経過時間を判定できるよう ISO 形式の投稿時刻とモードを記録）
            posted_at = datetime.now(timezone.utc)
            history_path = HISTORY_DIR / f"posted_{posted_at.strftime('%Y%m%d_%H%M%S')}.json"
            history_path.write_text(
                json.dumps(
                    {
                        "id": tweet_id,
                        "text": post_text,
                        "posted_at": posted_at.isoformat(),
                        "mode": mode,
                    },
                    ensure_ascii=False,
                    indent=2,
                ),
                encoding="utf-8",
            )
            return True
        except Exception as e:
            console.print(f"[red]投稿エラー: {e}[/red]")
            return False

    def run_with_mode(self, post_text: str, summary: str, posts: list[dict], mode: str) -> None:
        """モードに応じて処理を分岐"""
        self.show_draft(post_text)
        draft_path = self.save_draft(post_text, summary, posts)

        if mode == "draft":
            console.print("[yellow]draftモードのため投稿は行いません。[/yellow]")
            return

        if mode == "approve":
            answer = console.input("\n[bold]この内容で投稿しますか？ (y/N): [/bold]").strip().lower()
            if answer != "y":
                console.print("投稿をキャンセルしました。")
                return
            self.post(post_text, mode=mode)
            return

        if mode == "auto":
            # 安全装置
            require_first = self.safety.get("require_human_approval_first_runs", 5)
            history_count = len(list(HISTORY_DIR.glob("posted_*.json")))

            if history_count < require_first:
                console.print(
                    f"[bold yellow]安全装置: まだ投稿履歴が{history_count}件しかありません。"
                    f"最初の{require_first}回は承認が必要です。[/bold yellow]"
                )
                answer = console.input("強制的に投稿しますか？ (y/N): ").strip().lower()
                if answer != "y":
                    console.print("投稿をキャンセルしました。下書きは保存されています。")
                    return

            console.print("[bold red]⚠️  autoモードで投稿します[/bold red]")
            self.post(post_text, mode=mode)
            return

        console.print(f"[red]不明なモード: {mode}[/red]")
