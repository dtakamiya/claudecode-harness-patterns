# Analyze 手順とLLM出力形式

パスは①資料内 ②主題クラスタ（共有ID・用語集の語） ③資料横断（種別の組）とCS。
④カバレッジと⑤非機能は未実装。パックは毎回全体を決定的に再構成し、依存選択は
しない。不変パックはキャッシュで省く（実モデルが不明なら再利用しない）。

実行の本命は上限つき並列サブエージェントで、スクリプトがパック・状態・
キャッシュ・台帳を管理する。各サブエージェントは割り当てられたパックだけを
分離文脈で判定し、自分専用の出力ファイルだけを書き、メインへはpack_id・成否・
出力先・件数程度の短い状態だけを返す。モデルとeffortはパスごとに設定でき、
意味判定はOpus基準、Sonnetは同等性評価の参照があるパスだけ、effort上書きには
仕事の種類と評価に基づく理由が要る。決定的処理にLLMは使わない。

## 分析パックの出力

```json
{"pack_id": "...",
 "findings": [{"category": "矛盾", "sub_tags": ["数値"], "impact_proposed": "high",
   "confidence": "medium", "issue": "論点（1〜3文）", "alternatives": ["解釈A", "解釈B"],
   "evidence": [{"anchor": "REQ-LIST#r001", "text": "断片内の文言そのまま"}],
   "search_scope": null}],
 "attempt_id": "...", "examined_fragments": ["REQ-LIST#r001"]}
```

- `id`・状態・承認・抑制・`candidate_key`・出典の補完項目は出さない（未知キーは隔離）。
- 欠落は必要性の根拠引用＋ `search_scope: {"docs": パックの missing_search_docs, "terms": [2語以上]}` が必須。
  検索範囲はスクリプトが固定し、再検索してヒット0でなければ隔離する。引用はパック内のみ。
- 再確認は分析と別パック（出典断片が変わった課題だけ）。verdict は
  `still_present` / `resolved_candidate` / `unclear`。解消候補は自動で解消にならない。
- 全出力に割当の `attempt_id` を含める（旧試行の出力は受理されない）。

## 支持確認（CS）パックの出力

```json
{"pack_id": "...", "attempt_id": "...", "judgments": [{"candidate_key": "...", "evidence_anchor": "...",
  "verdict": "supported", "reason": "...", "exception_found": false}]}
```

引用が論点を支持するか、例外・優先規定で解消されないかだけを見る。
`not_supported` は台帳へ入れず隔離する。

## 独立監査パックの出力（明示選択時のみ）

```json
{"pack_id": "...", "attempt_id": "...", "items": [{"kind": "missed",
  "issue": "...", "evidence": [{"anchor": "...", "text": "断片内の文言そのまま"}],
  "related_ids": ["BRA-0001"]}]}
```

kindは missed／unsupported／classification／duplicate／coverage。分析・CSとは別の
エージェントと文脈で、見逃し・根拠不足・分類／影響の不整合・重複・カバレッジ表示の
ずれを見る。結果は人の判断待ちの監査候補であり、課題を書き換えない。標本監査で
網羅を主張しない。監査はパック単位で課題はアンカーが交わるものだけのため、パックをまたぐ重複・同一性は全件監査でも見えない。
