# 台帳と状態

正本は `ledger/state.json` 1ファイル（課題・質問・抑制・ゲート記録・run・同一性候補・
適用済み記入）。課題一覧 `ledger/issue-list.md` はそこから決定的に生成する主成果物で、
CSVは閲覧専用。安定IDは `BRA-0001` 形式で再利用しない。項目定義と状態遷移の正本は
設計書第22章と第26章。

runの状態: `planned` → `running` →（`budget_stopped` ⇄ `running`）→ `finalized`。
パック: `pending` → `issued` → `done`（不正出力は隔離して `pending`、3回で `failed`）。
台帳へ入るのは `finalize` の検証（全パック完了・原資料ハッシュ再照合・断片網羅）を
通ったときだけ。記入取り込みは全体停止（1件でも不正なら何も書かない）。
