"""投稿後の反応分析を担当するモジュール（自己改善ループの分析側）

data/history/ の投稿履歴から、投稿後一定時間（デフォルト6時間以上）が
経過した未分析の投稿を対象に、X APIで最新メトリクスを取得し、
prompts/analyze_reactions.txt の観点でLLM分析する。
分析結果は logs/ に日付付きMarkdownで保存する。
"""

from __future__ import annotations

import json
import os
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import tweepy
from rich.console import Console

from agent.llm import chat

console = Console()
ROOT_DIR = Path(__file__).parent.parent
DATA_DIR = ROOT_DIR / "data"
HISTORY_DIR = DATA_DIR / "history"
LOGS_DIR = ROOT_DIR / "logs"
PROMPTS_DIR = ROOT_DIR / "prompts"


class Analyzer:
    def __init__(self, config: dict[str, Any]):
        self.config = config
        self.genre = config.get("genre", "AIエージェント")
        self.analysis_cfg = config.get("analysis", {})
        self.min_hours = float(self.analysis_cfg.get("min_hours_after_post", 6))
        self.max_hours = float(self.analysis_cfg.get("max_hours_after_post", 24))

        bearer = os.getenv("X_BEARER_TOKEN")
        if not bearer:
            raise ValueError("X_BEARER_TOKEN が設定されていません。.env を確認してください。")

        # 読み取り専用クライアント（Bearer）
        self.client = tweepy.Client(bearer_token=bearer, wait_on_rate_limit=True)

    def _load_targets(self) -> list[dict[str, Any]]:
        """分析対象の投稿履歴を選ぶ

        条件: posted_at（ISO形式）があり、投稿後 min_hours 以上経過し、
        まだ分析済み（analyzed_at）でないもの。
        旧形式の履歴（posted_at 無し）は対象外として読み飛ばす。
        """
        if not HISTORY_DIR.exists():
            return []

        now = datetime.now(timezone.utc)
        targets = []
        for path in sorted(HISTORY_DIR.glob("posted_*.json")):
            try:
                record = json.loads(path.read_text(encoding="utf-8"))
            except (json.JSONDecodeError, OSError):
                console.print(f"[yellow]履歴ファイルを読み飛ばしました: {path.name}[/yellow]")
                continue

            posted_at_raw = record.get("posted_at")
            if not posted_at_raw:
                continue  # 旧形式（投稿時刻なし）は経過時間を判定できない
            if record.get("analyzed_at"):
                continue  # 分析済み

            try:
                posted_at = datetime.fromisoformat(posted_at_raw)
            except ValueError:
                continue
            if posted_at.tzinfo is None:
                posted_at = posted_at.replace(tzinfo=timezone.utc)

            elapsed_hours = (now - posted_at).total_seconds() / 3600
            if elapsed_hours < self.min_hours:
                continue

            record["_path"] = path
            record["_elapsed_hours"] = elapsed_hours
            targets.append(record)

        return targets

    def _fetch_metrics(self, tweet_ids: list[str]) -> dict[str, dict[str, Any]]:
        """X APIで最新メトリクスを取得する（取れた分だけ返す）"""
        metrics_by_id: dict[str, dict[str, Any]] = {}
        try:
            response = self.client.get_tweets(
                ids=tweet_ids,
                tweet_fields=["created_at", "public_metrics"],
            )
        except Exception as e:
            console.print(f"[red]X API エラー（メトリクス取得）: {e}[/red]")
            return metrics_by_id

        for tweet in response.data or []:
            m = tweet.public_metrics or {}
            metrics_by_id[str(tweet.id)] = {
                "replies": m.get("reply_count"),
                "quotes": m.get("quote_count"),
                "retweets": m.get("retweet_count"),
                "likes": m.get("like_count"),
                "impressions": m.get("impression_count"),
            }
        return metrics_by_id

    @staticmethod
    def _fmt(value: Any) -> str:
        return str(value) if value is not None else "未取得"

    def analyze(self) -> Path | None:
        """反応分析を実行し、レポートのパスを返す。対象が無ければ None。"""
        if not self.analysis_cfg.get("enabled", True):
            console.print("[yellow]analysis.enabled が false のため、反応分析をスキップします。[/yellow]")
            return None

        targets = self._load_targets()
        if not targets:
            console.print(
                "[yellow]分析対象の投稿がありません"
                f"（投稿後{self.min_hours:g}時間以上経過した未分析の投稿履歴が data/history/ にありません）。"
                "[/yellow]"
            )
            return None

        console.print(f"[cyan]📊 反応分析を開始します（対象 {len(targets)}件）[/cyan]")
        metrics_by_id = self._fetch_metrics([str(t["id"]) for t in targets])

        # LLMへ渡す投稿データを作成
        posts_text = []
        for i, t in enumerate(targets, 1):
            m = metrics_by_id.get(str(t["id"]), {})
            over_window = "（分析目安の時間窓を過ぎています）" if t["_elapsed_hours"] > self.max_hours else ""
            posts_text.append(
                f"## 投稿 {i}（ID: {t['id']}）\n"
                f"- 投稿時刻: {t.get('posted_at')}\n"
                f"- 経過時間: 約{t['_elapsed_hours']:.1f}時間{over_window}\n"
                f"- モード: {t.get('mode', 'unknown')}\n"
                f"- リプライ数: {self._fmt(m.get('replies'))}\n"
                f"- 引用数: {self._fmt(m.get('quotes'))}\n"
                f"- リポスト数: {self._fmt(m.get('retweets'))}\n"
                f"- いいね数: {self._fmt(m.get('likes'))}\n"
                f"- インプレッション数: {self._fmt(m.get('impressions'))}\n"
                f"- 本文:\n{t.get('text', '')}\n"
            )

        prompt_template = (PROMPTS_DIR / "analyze_reactions.txt").read_text(encoding="utf-8")
        system = prompt_template.replace("{{genre}}", self.genre)
        user_content = "以下が分析対象の投稿と最新メトリクスです:\n\n" + "\n".join(posts_text)

        console.print("[cyan]🧠 反応を分析中...[/cyan]")
        analysis = chat(system=system, user=user_content, temperature=0.4)

        # レポートを logs/ に保存
        LOGS_DIR.mkdir(parents=True, exist_ok=True)
        now = datetime.now(timezone.utc)
        report_path = LOGS_DIR / f"analysis_{now.strftime('%Y%m%d_%H%M%S')}.md"

        header_lines = [
            f"# 反応分析レポート {now.strftime('%Y-%m-%d %H:%M UTC')}",
            "",
            f"対象: {len(targets)}件（投稿後{self.min_hours:g}時間以上経過・未分析の投稿）",
            "",
            "## 対象投稿とメトリクス",
            "",
        ]
        for t in targets:
            m = metrics_by_id.get(str(t["id"]), {})
            header_lines.append(
                f"- ID {t['id']} / 経過 約{t['_elapsed_hours']:.1f}時間 / "
                f"リプライ {self._fmt(m.get('replies'))} / 引用 {self._fmt(m.get('quotes'))} / "
                f"リポスト {self._fmt(m.get('retweets'))} / いいね {self._fmt(m.get('likes'))} / "
                f"インプレッション {self._fmt(m.get('impressions'))}"
            )
        header_lines += ["", "## 分析結果", "", analysis, ""]

        report_path.write_text("\n".join(header_lines), encoding="utf-8")
        console.print(f"[green]✓ 分析レポートを保存しました: {report_path}[/green]")

        # 履歴に分析済みマークとメトリクススナップショットを記録（二重分析の防止）
        for t in targets:
            record = {k: v for k, v in t.items() if not k.startswith("_")}
            record["analyzed_at"] = now.isoformat()
            record["metrics_snapshot"] = metrics_by_id.get(str(t["id"]), {})
            t["_path"].write_text(
                json.dumps(record, ensure_ascii=False, indent=2), encoding="utf-8"
            )

        return report_path
