#!/usr/bin/env python3
"""
AI Agent Publisher（開発版）
Xをリサーチ → まとめ → strategy.md に沿って投稿文作成 → 投稿
さらに投稿後の反応分析 → strategy.md 更新の自己改善ループを持つ。

土台: x-research-agent（エンジン） + ai-agent-publisher 設計書（戦略・自己改善ループ）
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

import yaml
from dotenv import load_dotenv
from rich.console import Console
from rich.panel import Panel

from agent.researcher import Researcher
from agent.summarizer import Summarizer
from agent.writer import Writer
from agent.poster import Poster
from agent.analyzer import Analyzer
from agent.strategist import Strategist

console = Console()
ROOT = Path(__file__).parent


def load_config(path: Path) -> dict:
    if not path.exists():
        console.print(f"[red]設定ファイルが見つかりません: {path}[/red]")
        console.print("config.example.yaml をコピーして config.yaml を作成してください。")
        sys.exit(1)
    with path.open(encoding="utf-8") as f:
        return yaml.safe_load(f)


def run_analysis(config: dict) -> None:
    """反応分析のみ実行"""
    analyzer = Analyzer(config)
    analyzer.analyze()


def run_update_strategy(config: dict) -> None:
    """反応分析 → 戦略更新まで実行"""
    analyzer = Analyzer(config)
    report_path = analyzer.analyze()
    strategist = Strategist(config)
    strategist.update(report_path)


def main() -> None:
    parser = argparse.ArgumentParser(description="AI Agent Publisher（開発版）")
    parser.add_argument("--genre", type=str, help="上書き用ジャンル")
    parser.add_argument(
        "--mode",
        type=str,
        choices=["draft", "approve", "auto"],
        help="動作モード (draft=下書きのみ / approve=承認制 / auto=完全自動)",
    )
    parser.add_argument(
        "--analyze",
        action="store_true",
        help="反応分析のみ実行（投稿後6時間以上経った未分析の投稿が対象）",
    )
    parser.add_argument(
        "--update-strategy",
        action="store_true",
        help="反応分析を実行し、続けて strategy.md を更新する",
    )
    parser.add_argument("--config", type=str, default="config.yaml", help="設定ファイルパス")
    args = parser.parse_args()

    load_dotenv()
    config = load_config(ROOT / args.config)

    # CLI引数で上書き
    if args.genre:
        config["genre"] = args.genre
    if args.mode:
        config.setdefault("posting", {})["mode"] = args.mode

    genre = config.get("genre", "AIエージェント")
    mode = config.get("posting", {}).get("mode", "draft")
    tone = config.get("tone", "opinionated")

    console.print(
        Panel(
            f"[bold]ジャンル[/bold]: {genre}\n"
            f"[bold]トーン[/bold]: {tone}\n"
            f"[bold]モード[/bold]: {mode}",
            title="AI Agent Publisher",
            border_style="blue",
        )
    )

    # 自己改善ループ側の実行（通常の投稿フローとは独立）
    if args.analyze:
        run_analysis(config)
        return
    if args.update_strategy:
        run_update_strategy(config)
        return

    if mode == "auto":
        console.print(
            "[bold red]⚠️  完全自動モードです。アカウント凍結リスクがあります。[/bold red]\n"
            "最初のうちは --mode draft または --mode approve を強く推奨します。\n"
        )

    # 1. リサーチ
    researcher = Researcher(config)
    posts = researcher.search()
    if not posts:
        console.print("[yellow]リサーチ結果が空のため終了します。[/yellow]")
        return

    # 2. まとめ
    summarizer = Summarizer(config)
    summary = summarizer.summarize(posts)
    console.print(Panel(summary, title="まとめ", border_style="green"))

    # 3. 投稿文作成（strategy.md / BOT_ROLE.md を参照文脈に取り込む）
    writer = Writer(config)
    post_text = writer.write(summary)

    # 4. 投稿処理
    poster = Poster(config)
    poster.run_with_mode(post_text, summary, posts, mode)


if __name__ == "__main__":
    main()
