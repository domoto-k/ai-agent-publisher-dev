"""戦略更新を担当するモジュール（自己改善ループの更新側）

最新の反応分析レポート（logs/analysis_*.md）と現在の strategy.md を読み、
prompts/update_strategy.txt の観点でLLMに strategy.md の更新版を生成させる。
差し替え前に旧版を strategy_history/ へ日付付きでバックアップし、
experiments/records.md に仮説・結果の記録を追記する。
"""

from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from rich.console import Console

from agent.llm import chat

console = Console()
ROOT_DIR = Path(__file__).parent.parent
LOGS_DIR = ROOT_DIR / "logs"
PROMPTS_DIR = ROOT_DIR / "prompts"
STRATEGY_PATH = ROOT_DIR / "strategy.md"
HISTORY_DIR = ROOT_DIR / "strategy_history"
EXPERIMENTS_DIR = ROOT_DIR / "experiments"
MARKER = "---STRATEGY---"


class Strategist:
    def __init__(self, config: dict[str, Any]):
        self.config = config
        self.genre = config.get("genre", "AIエージェント")
        self.analysis_cfg = config.get("analysis", {})

    def _latest_analysis(self) -> Path | None:
        if not LOGS_DIR.exists():
            return None
        files = sorted(LOGS_DIR.glob("analysis_*.md"))
        return files[-1] if files else None

    def update(self, analysis_path: Path | None = None) -> bool:
        """戦略更新を実行する。実行したら True、対象が無ければ False。"""
        if not self.analysis_cfg.get("enabled", True):
            console.print("[yellow]analysis.enabled が false のため、戦略更新をスキップします。[/yellow]")
            return False
        if not self.analysis_cfg.get("update_strategy_enabled", True):
            console.print(
                "[yellow]analysis.update_strategy_enabled が false のため、戦略更新をスキップします。[/yellow]"
            )
            return False

        analysis_path = analysis_path or self._latest_analysis()
        if analysis_path is None or not analysis_path.exists():
            console.print("[yellow]分析レポートが logs/ に無いため、戦略更新をスキップします。[/yellow]")
            return False
        if not STRATEGY_PATH.exists():
            console.print("[red]strategy.md が見つかりません。戦略更新を中止します。[/red]")
            return False

        current_strategy = STRATEGY_PATH.read_text(encoding="utf-8")
        analysis_text = analysis_path.read_text(encoding="utf-8")

        prompt_template = (PROMPTS_DIR / "update_strategy.txt").read_text(encoding="utf-8")
        system = prompt_template.replace("{{genre}}", self.genre)
        user_content = (
            f"# 直近の反応分析レポート（{analysis_path.name}）\n\n{analysis_text}\n\n"
            f"---\n\n# 現在の strategy.md\n\n{current_strategy}\n\n"
            "上記の分析結果を踏まえて、指定の出力形式で strategy.md の更新版を作成してください。"
        )

        console.print("[cyan]🧭 strategy.md の更新案を生成中...[/cyan]")
        result = chat(system=system, user=user_content, temperature=0.4)

        # 出力を「変更理由」と「更新後の strategy.md 全文」に分離する
        if MARKER not in result:
            console.print(
                "[red]LLMの出力に区切り（---STRATEGY---）が無いため、strategy.md は差し替えませんでした。[/red]"
            )
            return False
        reason_part, new_strategy = result.split(MARKER, 1)
        change_reason = reason_part.strip()
        new_strategy = new_strategy.strip()
        if not new_strategy:
            console.print("[red]更新後の strategy.md が空のため、差し替えませんでした。[/red]")
            return False

        now = datetime.now(timezone.utc)

        # 旧版をバックアップしてから差し替える
        HISTORY_DIR.mkdir(parents=True, exist_ok=True)
        backup_path = HISTORY_DIR / f"strategy_{now.strftime('%Y%m%d_%H%M%S')}.md"
        backup_path.write_text(current_strategy, encoding="utf-8")
        STRATEGY_PATH.write_text(new_strategy + "\n", encoding="utf-8")
        console.print(f"[green]✓ strategy.md を更新しました（旧版: {backup_path}）[/green]")

        # experiments/ に仮説・結果の記録を追記する
        EXPERIMENTS_DIR.mkdir(parents=True, exist_ok=True)
        records_path = EXPERIMENTS_DIR / "records.md"
        entry = (
            f"\n## {now.strftime('%Y-%m-%d %H:%M UTC')} 戦略更新\n\n"
            f"- 参照した分析レポート: logs/{analysis_path.name}\n"
            f"- 旧 strategy.md のバックアップ: strategy_history/{backup_path.name}\n\n"
            f"{change_reason}\n"
        )
        with records_path.open("a", encoding="utf-8") as f:
            if records_path.stat().st_size == 0:
                f.write("# 実験・戦略更新の記録\n")
            f.write(entry)
        console.print(f"[green]✓ 実験記録を追記しました: {records_path}[/green]")

        return True
