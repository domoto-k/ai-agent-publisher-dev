# AI Agent Publisher（開発版）

X（Twitter）から指定ジャンルをリサーチし、まとめ・投稿文作成・投稿までを行うエージェントに、**投稿後の反応分析 → 戦略更新の自己改善ループ**を実装した開発版です。

## 土台

このプロジェクトは2つの素材を組み合わせて作られています。

- **x-research-agent**（エンジン側）: リサーチ → まとめ → 投稿文生成 → 投稿のPython実装、安全設計（draft / approve / auto モード、最初のN回は強制承認）
- **ai-agent-publisher 設計書**（戦略側）: `strategy.md`（Xアルゴリズムを意識した現在の戦略）、`BOT_ROLE.md`（役割定義）、反応分析と戦略更新のプロンプト、experiments / logs / memory の記録設計

設計書はもともとGrok Botに読み込ませる文書一式でしたが、本開発版ではその戦略と自己改善ループをPythonコード側に実装しています。

## 自己改善ループ（サイクル）

```
1. リサーチ        Xからジャンルの有力投稿を収集（リプライ数・引用数も取得）
2. まとめ          Grok（xAI API）で要点を抽出
3. 投稿文作成      strategy.md と BOT_ROLE.md を参照文脈に取り込んで生成
4. 投稿            draft / approve / auto（安全装置あり）。履歴に投稿時刻（ISO形式）とモードを記録
5. 反応分析        投稿後6時間以上経った未分析の投稿を対象に、X APIで最新メトリクスを再取得しLLM分析
                   → logs/analysis_YYYYMMDD_HHMMSS.md に保存
6. 戦略更新        最新の分析結果をもとに strategy.md を更新
                   → 旧版は strategy_history/ にバックアップ、experiments/records.md に変更理由を記録
```

次回の投稿文作成（3）では更新された strategy.md が読み込まれるため、分析結果が次の投稿に反映されます。

## 重要なお知らせ（必ず読んでください）

- **完全自動投稿はアカウント凍結リスクがあります**。最初は必ず「承認制」か「下書き」で運用してください。
- X APIは有料です。Developer Portalでアプリを作成し、課金プランを確認してください。
- 他者の投稿をそのまま転載しないでください。引用・要約・自分の視点を加える運用を推奨します。
- 戦略更新（`--update-strategy`）は strategy.md を自動で書き換えます。旧版は必ず `strategy_history/` に残りますが、更新内容は定期的に目視確認してください。
- 本リポジトリは教育・個人利用目的のスターターです。本番運用時は自身の責任で利用してください。

## 必要環境

- Python 3.10+
- xAI API Key（Grok）
- X (Twitter) API credentials（Bearer Token + OAuth 1.0a）

## セットアップ

```bash
# 1. クローン
git clone https://github.com/YOUR_USERNAME/ai-agent-publisher-dev.git
cd ai-agent-publisher-dev

# 2. 仮想環境
python -m venv .venv
source .venv/bin/activate   # Windows: .venv\Scripts\activate

# 3. 依存関係
pip install -r requirements.txt

# 4. 環境変数
cp .env.example .env
# .env を編集してキーを入れる

# 5. 設定
cp config.example.yaml config.yaml
# config.yaml でジャンルや投稿スタイル、analysis セクションを設定
```

## 使い方

### 1. 下書き作成（推奨・最初のテスト）

```bash
python main.py --mode draft
```

リサーチ → まとめ → 投稿文を作成し、`data/drafts/` に保存します。投稿はしません。

### 2. 承認制で投稿

```bash
python main.py --mode approve
```

生成された投稿文を表示し、`y` を入力すると投稿します。投稿できると `data/history/` に投稿時刻とモードを含む履歴JSONが保存されます。

### 3. 完全自動（非推奨・自己責任）

```bash
python main.py --mode auto
```

安全装置として、投稿履歴が `safety.require_human_approval_first_runs`（デフォルト5件）に満たない間は、autoモードでも強制的に承認を求めます。

### 4. 反応分析のみ

```bash
python main.py --analyze
```

`data/history/` の履歴のうち、投稿後 `analysis.min_hours_after_post`（デフォルト6時間）以上経過した未分析の投稿を対象に、X APIで最新メトリクス（リプライ数 / 引用数 / リポスト数 / いいね数 / インプレッション数 ※取れる範囲）を取得し、LLMが「会話は生まれたか」を軸に分析します。結果は `logs/analysis_*.md` に保存され、対象の履歴には分析済みマークが付きます（同じ投稿を二重に分析しません）。

対象が無い場合はその旨を表示して正常終了します。

### 5. 反応分析 → 戦略更新

```bash
python main.py --update-strategy
```

反応分析を実行したうえで、最新の分析レポートと現在の strategy.md をもとにLLMが strategy.md の更新版を生成します。

- 旧 strategy.md は `strategy_history/strategy_YYYYMMDD_HHMMSS.md` にバックアップされてから差し替わります
- 変更理由と参照した分析レポートは `experiments/records.md` に追記されます
- `analysis.update_strategy_enabled: false` の場合は戦略更新だけを止められます

### 6. 定期実行例（cron）

```cron
# 毎朝: 下書き作成
0 8 * * * cd /path/to/ai-agent-publisher-dev && .venv/bin/python main.py --mode draft
# 夜: 反応分析と戦略更新
0 22 * * * cd /path/to/ai-agent-publisher-dev && .venv/bin/python main.py --update-strategy
```

## 設定ファイル（config.yaml）の主な項目

```yaml
genre: "AIエージェント"
tone: "opinionated"          # informative / casual / opinionated

research:
  hours_back: 36
  min_likes: 15
  max_results: 40

posting:
  mode: "auto"               # draft | approve | auto（CLIの --mode が優先）
  max_length: 280

safety:
  require_human_approval_first_runs: 5

analysis:                    # 自己改善ループの設定
  enabled: true
  min_hours_after_post: 6    # 投稿後この時間以上で分析対象
  max_hours_after_post: 24   # 分析の目安の上限
  update_strategy_enabled: true
```

## プロジェクト構成

```
ai-agent-publisher-dev/
├── main.py                  # エントリーポイント（--analyze / --update-strategy 対応）
├── strategy.md              # 現在の戦略（投稿生成に読み込まれ、分析結果で更新される）
├── BOT_ROLE.md              # Bot役割定義（投稿生成の参照文脈）
├── config.example.yaml
├── .env.example
├── requirements.txt
├── agent/
│   ├── llm.py               # xAI (Grok) API 共通
│   ├── researcher.py        # Xリサーチ（リプライ数・引用数も取得）
│   ├── summarizer.py        # まとめ
│   ├── writer.py            # 投稿文生成（strategy.md / BOT_ROLE.md を取り込む）
│   ├── poster.py            # 投稿処理（安全装置・履歴記録）
│   ├── analyzer.py          # 反応分析 → logs/ にレポート保存
│   └── strategist.py        # 戦略更新（バックアップ + 実験記録）
├── prompts/
│   ├── research.txt
│   ├── summarize.txt
│   ├── write_post.txt
│   ├── analyze_reactions.txt   # 設計書 prompts/analyze_reactions.md が正本
│   └── update_strategy.txt     # 設計書 prompts/update_strategy.md が正本
├── experiments/             # 仮説・実験と戦略更新の記録（records.md）
├── logs/                    # 反応分析レポート（analysis_*.md）
├── memory/                  # 長期的な学び・勝ちパターン（手動で蓄積）
├── strategy_history/        # strategy.md の旧版バックアップ
└── data/                    # .gitignore 対象（実行時に自動作成）
    ├── drafts/              # 下書き保存先
    └── history/             # 投稿履歴JSON
```

## 注意事項・ベストプラクティス

1. 最初の1〜2週間は必ず `draft` または `approve` モードで運用する
2. 反応分析は投稿から6〜24時間後が目安（`--analyze` は6時間未満の投稿を自動で除外する）
3. strategy.md の自動更新は「1回の結果で極端に振れない」前提で設計されているが、差分は `strategy_history/` と見比べて定期的に確認する
4. 引用する場合は出典を明記する
5. 投稿頻度は1日1〜3回程度に抑える
6. Xの自動化ポリシーを定期的に確認する

## ライセンス

MIT

## 免責

本ツールの利用により発生したアカウント制限・凍結・その他の損害について、作者は一切の責任を負いません。
