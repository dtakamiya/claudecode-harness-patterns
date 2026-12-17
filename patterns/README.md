# ハーネス適用ガイド

ファイル数は目安とし、リスク、波及範囲、再開性を優先する。

AI支援変更の設計意図は[Change Intent Record](change-intent-record.md)を共通規約とする。

| 判断軸 | Micro Bugfix | Lightweight Feature | Development | Incident Response |
|---|---|---|---|---|
| 主用途 | 原因が特定できる局所バグ | 受入条件が確定した小機能 | 要件・設計を含む開発 | 本番サービス障害の収束 |
| 規模目安 | 1〜3ファイル | 1〜10ファイル | 10ファイル超または複数コンポーネント | 影響と運用リスクで判定 |
| 期間 | 単一セッション | 単一セッション | 複数セッション | 復旧と観測窓の完了まで |
| 状態管理 | 一時checkpoint | 一時checkpoint | 永続progress/handoff | incident state/timeline/handoff |
| 即時昇格条件 | 原因不明、認証・認可・秘密情報 | 設計判断、DB migration、破壊的API変更 | 本番障害・緊急操作 | セキュリティインシデント |

1〜2ファイルの機能追加は、リスクが局所的で受入条件が確定していればLightweight Featureを使う。機能固有の文書は原則`docs/features/<feature-id>/`へまとめ、複数機能で共有する規約・ADRだけを共有ディレクトリへ置く。

進行中の本番障害、緊急の本番操作、復旧確認と引継ぎが必要な場合は、コード変更規模にかかわらず[Incident Response Harness](claude-code-incident-response-harness/README.md)を使う。復旧後の恒久修正は適切な開発ハーネスへ戻す。

Jiraを受付・同期の制御レイヤとして使う場合は、[Jira Ticket Harness](claude-code-jira-ticket-harness/README.md)でチケットを正規化し、作業の規模とリスクに応じて既存の4方式へ振り分ける。

振る舞いを変えないリファクタリングを毎日無人で1件ずつ進めたい場合は、[Scheduled Refactoring Harness](claude-code-scheduled-refactoring-harness/README.md)を使う。スケジュール起動、探索と提案起票、無人実行の運用ガードを定める層であり、チケットの取込みと書戻しはJira Ticket Harness、1件の実装はMicro BugfixまたはLightweight Featureを使うため、上表の4方式とは適用レイヤが異なる。

共通の人間承認ルールは[Human Gate Policy](human-gate-policy.md)を正本とする。

cronや定期タスクで無人ループとして動かす場合は、[Loop Guard Policy](loop-guard-policy.md)に従い、成功を検証で判定し、止まる条件と予算を設ける。回をまたぐ作業状態の受け渡しは[Loop State Handoff](loop-state-handoff.md)に、子への委譲の結果の受け取りは[Loop Completion Events](loop-completion-events.md)に、試行ごとのモデルとeffortの選び方は[Loop Model Escalation](loop-model-escalation.md)に従う。

人間が定型のプロンプトで回している出荷（commitからmergeまで）や指示ファイルの調整を手順にまとめる場合は、[Outer Loop Closure](outer-loop-closure.md)を使う。

ハーネスを構成する部品（コマンド、ロール、権限）の蓄積・配布・一貫性維持は、[Cookbook Harness](claude-code-cookbook-harness/README.md)を参照する。上表の4方式が1タスクの遂行手順を定めるのに対し、こちらは適用レイヤが異なるため併用できる。ただし人間承認の正本は[Human Gate Policy](human-gate-policy.md)のままとし、同パターンのロール定義で既存の2軸Reviewを置き換えない。

工程管理のない場面（単発PR、他リポジトリ、コミット前の自己チェック）でのレビューは、[Review Skill](claude-code-review-skill/README.md)を使う。反証ゲートでprecisionを担保し、設計上コードを変更しない。Development HarnessのPHASE-9レビューエージェントとは適用レイヤが異なるため、こちらが既存の2軸Reviewを置き換えることはない。

GitLab MR で公式 Claude Code レビューを使う場合は、[Claude Code GitLab Review Wrapper](claude-code-gitlab-review-wrapper/README.md)（設計段階・未実装）を見てください。Review Skill が工程非依存の汎用 diff レビュー本体であるのに対し、こちらはレビュー本体を作らず、公式ローカル `/code-review` のテキスト出力を正規化して、diff の該当行へインライン thread として投稿し、対応者のコメントと実際の修正内容の照合を経てからでないと閉じない状態管理と、除外監査の記録を担う連携層です。公式 `--comment` が GitLab では単一 note になる部分を補うもので、Scheduled Refactoring Harness の credential 分離と Outer Loop Closure の `NOT_RUN` 規約を前提にします。実 GitLab 環境での検証と効果測定は未実施であり、導入は Phase 0 の実測と影の記録実験から始める設計です。

インシデント/障害の**チケット記述**そのものをレビューしたい場合（PIR会議前、チケットクローズ前のセルフチェック）は、[Jira Incident Review Skill](claude-code-jira-review-skill/README.md)を使う。貼り付けたチケット本文だけを対象に、必須フィールド・タイムライン・根本原因・アクションアイテムの質と、すり抜け工程や再発防止の実効性という品質プロセスの穴を、チェックリスト全項目に合否を付けて指摘する。Incident Response Harnessが対応中の進行を担うのに対し、こちらは事後のチケット品質に限る。

## 参考資料

- [Claude CodeのモデルとEffortの選び方](assets/claude-code-model-effort-selection-guide.png)
