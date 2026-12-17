# Claude Code Harness Patterns

Claude Codeを利用した開発ハーネスの再利用可能な設計パターンをまとめるリポジトリです。

## Patterns

- [Claude Code Development Harness](patterns/claude-code-development-harness/README.md) — 要件定義から実装完了までを、成果物、独立レビュー、品質ゲート、状態管理で制御するパターン
- [Claude Code Jira Ticket Harness](patterns/claude-code-jira-ticket-harness/README.md) — Jiraチケットを安全に取り込み、適切な開発ハーネスへ振り分け、証跡をJiraへ冪等に書き戻すパターン
- [Claude Code Scheduled Refactoring Harness](patterns/claude-code-scheduled-refactoring-harness/README.md) — launchdで毎日起動し、人間が着手を許可したJiraチケットのリファクタリングをMR・pipeline確認まで進め、チケットが無い日は候補を探索して提案を起票するパターン
- [Claude Code Lightweight Feature Harness](patterns/claude-code-lightweight-feature-harness/README.md) — 3〜10ファイル程度の小規模機能追加を、単一セッションのTDDと最小限のレビューで進めるパターン
- [Claude Code Micro Bugfix Harness](patterns/claude-code-micro-bugfix-harness/README.md) — 再現条件が明確な局所バグを、回帰テストと最小修正で直す最軽量パターン
- [Claude Code Incident Response Harness](patterns/claude-code-incident-response-harness/README.md) — 本番サービス障害を、明示承認、single-writer、構造化記録、復旧検証で安全に収束させるパターン
- [Human Gate Policy](patterns/human-gate-policy.md) — 全ハーネス共通のリスク階層、承認対象、Decision Packet、失効、役割分離を定めるポリシー
- [Loop Guard Policy](patterns/loop-guard-policy.md) — 定期・反復実行するループの成功を決定論的な検証で判定し、事前ゲート・予算・自動休止で止まる条件を定めるポリシー
- [Loop State Handoff](patterns/loop-state-handoff.md) — 無人ループが回をまたいで作業状態を引き継ぐため、状態の書込みをスクリプトに限り、1回1項目・項目lease・短い引継ぎメモで受け渡す規約
- [Loop Completion Events](patterns/loop-completion-events.md) — 無人ループの子が終了時に必ず完了イベントを残し、親は見回りや催促をせず、イベントと期限切れの判定で結果を受け取る規約
- [Loop Model Escalation](patterns/loop-model-escalation.md) — 無人ループの各試行のモデルとeffortを作業の種類で決めた安い段から始め、決定論的な検証に落ちたときだけ1段上げる規約
- [Outer Loop Closure](patterns/outer-loop-closure.md) — 人間が定型プロンプトで回していた出荷（commit〜merge）と指示ファイルの調整を、レビュー判定・修正上限・承認の失効・効果測定を持つループに置き換える規約
- [Change Intent Record](patterns/change-intent-record.md) — AI支援変更の目的、設計上の理由、制約、検証可能なリンクを短く残す共通規約
- [Claude Code Cookbook Harness](patterns/claude-code-cookbook-harness/README.md) — ハーネスを能力の配布物として構成し、二面公開、権限拘束ロール、構造検証で一貫性を保つパターン
- [Claude Code Review Skill](patterns/claude-code-review-skill/README.md) — 工程非依存の汎用レビュースキルを、反証ゲートと権限拘束でprecision優先に設計するパターン
- [Claude Code Jira Incident Review Skill](patterns/claude-code-jira-review-skill/README.md) — 貼り付けたJiraのインシデント/障害チケットを、記述の質と品質プロセスの穴（検知・テスト・再発防止）でレビューする網羅型スキルのパターン
- [Claude Code Business Requirements Analyze Skill](patterns/claude-code-business-requirements-analyze-skill/README.md) — 業務要件資料群の曖昧・矛盾・未決を出典つきで検査して課題一覧Markdownを出し、Clarify型質問と再Analyzeで解消を管理するスキルの設計パターン（設計段階・未実装）
- [Claude Code GitLab Review Wrapper](patterns/claude-code-gitlab-review-wrapper/README.md) — 公式ローカル `/code-review` を薄くラップし、GitLab MR で指摘ごとのインライン thread と、対応コメントと実修正の照合を経る無言クローズのないクローズ管理を、決定的スクリプトと監査記録で担保するパターン（設計段階・未実装）

## Research

- [Claude Code 開発ハーネスの再利用可能な設計パターン調査](research/claude-code-development-harness-patterns.md) — 公式ドキュメント中心の13パターン網羅調査
- [コミュニティ実装事例からの再利用可能パターン調査](research/community-harness-implementations-2026.md) — Ralph Wiggum、GAN型Evaluator、Agent Teams、Meta-Harnessなど実際のOSS実装からの調査
- [Claude Code障害対応ハーネス設計の調査根拠](research/claude-code-incident-response-harness-pattern.md) — 公式資料から承認、single-writer、再試行、監査、handoffを導出した調査
- [AI生成コードの設計意図トレーサビリティ調査](research/ai-generated-code-design-intent-traceability.md) — 長期保守上のリスク、限定条件、反証、実務上の対策を一次資料から整理
- [Claude Code BDD開発ハーネス設計の調査](research/claude-code-bdd-development-harness-pattern.md) — Gherkin/ATDDをエージェントで駆動する設計要素と失敗モード、独立パターン化の可否
- [業務要件資料の曖昧・矛盾・未決を洗い出すスキルの調査](research/business-requirements-analyze-skill-research.md) — Spec Kit clarify/analyzeの実物、要件品質の標準・研究、LLM検出の証拠と限界、Skill実装形の調査
