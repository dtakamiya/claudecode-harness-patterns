# 導入手順

前提: Bash＋`python3`（Python 3.10以上を想定、標準ライブラリのみ。導入版は実機確認）。WindowsはGit Bashがある構成のみ。必要なClaude Code最小版は公式で確認できておらず未検証。
実機（現場相当・Mac）は未確認で、確認できるまで機密資料に使わない。

1. `business-requirements-analyze/` をプロジェクトの `.claude/skills/business-requirements-analyze/` へ置く。
2. `business-requirements-analyze/config/bra.config.example.json` を基に、プロジェクト直下へ
   `bra.config.json` を書く。入力保管先（プロジェクト相対）、承認済み資料区分、承認済み
   取得元、保持期間、計画投入文字数の予算、IDパターンは案件ごとに決める。実行方式は
   既定 `subagents`（並列上限つき）。モデル／effortはパスごとに設定し、意味判定はOpus基準、
   Sonnetは同等性評価の参照があるパスだけ、effort上書きには理由が要る。宣言された実モデルは
   出所つきで書くか、不明なら `null`（不明ではキャッシュを再利用しない）。
3. `ledger/` と入力保管を `.gitignore` へ入れる（preflightが検査する。例外は承認参照つきのみ）。
4. `python3 .claude/skills/business-requirements-analyze/scripts/bra.py --project-dir <プロジェクトルート> deny-fragment` の断片をプロジェクトの `.claude/settings.json` へ手で入れ（`/path` は設定の出所にアンカーするため、Claude Codeはプロジェクトルートから起動する）、**入力保管への Read/Edit deny が
   実機で効くことを確認する**。入力保管先を変えたら再生成まで実行しない。
5. 同じ形の `agent-definitions` でパスごとのカスタムサブエージェント定義を生成し、
   `ledger/generated/agents/` の5ファイル（分析3・CS・監査）をプロジェクトの `.claude/agents/` へコピーする。
   設定のモデル／effortを変えたら再生成して入れ直す（preflightが不整合を止める）。
   実機で並列起動と権限プロンプトの出方、`/tasks` のモデル表示、allowlist置換時の警告、managed／`--agents`／nested定義の同名衝突、引用つきBash規則の一致を確認する。実モデルと実効effortを確認して宣言へ書く（不明ではキャッシュ再利用しない）。
   サブエージェントが使えない環境でだけ、明示的に `execution.mode: "main_batch"` を選ぶ。
6. Excel・PPT・MD・Confluence等の取得・変換器／アダプタは現場で実装し（設計・契約・受入条件は reference/intake.md。context-forgeを参照先としてよい）、原本／生データ・正規化結果・`intake.json` を
   入力保管の `inbox/` へ置く（形は `../examples/fictional-project/`、規約は
   `business-requirements-analyze/reference/intake.md`）。
7. 資料区分ごとの実行基盤承認を済ませてから `/business-requirements-analyze analyze`。
   まず `estimate` でパック数と計画投入文字数を見るのが安全。

テスト: `python3 -m unittest discover -s business-requirements-analyze/tests`
（固定入力／模擬サブエージェント出力の決定的テスト。検出率の測定ではなく、Claude Code実機の並列起動・モデル実効・権限は未検証）。

未実装は `business-requirements-analyze/reference/unimplemented.md`。設計の正本は
`../docs/design.md` 第26章。
