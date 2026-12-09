"""X上のリサーチを担当するモジュール"""

from __future__ import annotations

import os
from datetime import datetime, timedelta, timezone
from typing import Any

import tweepy
from rich.console import Console

console = Console()


class Researcher:
    def __init__(self, config: dict[str, Any]):
        self.config = config
        self.research_cfg = config.get("research", {})
        self.genre = config.get("genre", "AIエージェント")

        bearer = os.getenv("X_BEARER_TOKEN")
        if not bearer:
            raise ValueError("X_BEARER_TOKEN が設定されていません。.env を確認してください。")

        self.client = tweepy.Client(bearer_token=bearer, wait_on_rate_limit=True)

    def search(self) -> list[dict[str, Any]]:
        """ジャンルに関連する最近の投稿を取得する"""
        hours_back = self.research_cfg.get("hours_back", 36)
        min_likes = self.research_cfg.get("min_likes", 15)
        max_results = min(self.research_cfg.get("max_results", 40), 100)

        # シンプルなクエリ（本番ではもっと洗練させる）
        query = (
            f'("AI agent" OR "AIエージェント" OR "エージェント開発" OR "autonomous agent") '
            f"-is:retweet -is:reply lang:ja OR lang:en"
        )

        start_time = datetime.now(timezone.utc) - timedelta(hours=hours_back)

        console.print(f"[cyan]🔍 リサーチ開始[/cyan] ジャンル: {self.genre}")
        console.print(f"  期間: 直近{hours_back}時間 / 最低いいね: {min_likes}")

        try:
            response = self.client.search_recent_tweets(
                query=query,
                max_results=max_results,
                start_time=start_time,
                tweet_fields=["created_at", "public_metrics", "lang", "author_id", "text"],
                expansions=["author_id"],
                user_fields=["username", "name", "public_metrics"],
            )
        except Exception as e:
            console.print(f"[red]X API エラー: {e}[/red]")
            return []

        if not response.data:
            console.print("[yellow]該当する投稿が見つかりませんでした[/yellow]")
            return []

        users = {u.id: u for u in (response.includes.get("users") or [])}
        results = []

        for tweet in response.data:
            metrics = tweet.public_metrics or {}
            likes = metrics.get("like_count", 0)
            if likes < min_likes:
                continue

            author = users.get(tweet.author_id)
            results.append(
                {
                    "id": tweet.id,
                    "text": tweet.text,
                    "likes": likes,
                    "retweets": metrics.get("retweet_count", 0),
                    "replies": metrics.get("reply_count", 0),
                    "quotes": metrics.get("quote_count", 0),
                    "created_at": str(tweet.created_at),
                    "lang": tweet.lang,
                    "author": author.username if author else "unknown",
                    "author_name": author.name if author else "unknown",
                }
            )

        # いいね数でソート
        results.sort(key=lambda x: x["likes"], reverse=True)
        console.print(f"[green]✓ {len(results)}件の有力投稿を取得[/green]")
        return results
