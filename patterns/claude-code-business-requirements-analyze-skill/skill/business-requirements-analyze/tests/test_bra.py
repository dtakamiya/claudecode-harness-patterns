"""Deterministic tests with a fixed fake LLM. No detection-rate claims."""
import importlib.util, json, os, shutil, subprocess, sys, tempfile, unittest
from pathlib import Path

SKILL = Path(__file__).resolve().parent.parent
PATTERN = SKILL.parent.parent
BRA = SKILL / "scripts" / "bra.py"
spec = importlib.util.spec_from_file_location("bra", BRA)
bra = importlib.util.module_from_spec(spec); spec.loader.exec_module(bra)

class Case(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.root = Path(self.tmp) / "proj"
        shutil.copytree(PATTERN / "examples" / "fictional-project", self.root)
        self.issue = "「上長」が課長か部長か決まらない。"
        self.llm_finding = True; self.bad_quote = False; self.audit_item = False; self.recheck_verdict = "still_present"; self.ev_anchor = "REQ-LIST#r001"; self.ev_text = None
        self.install_agents()
    def install_agents(self):
        self.cli("deny-fragment"); self.cli("agent-definitions")
        dst = self.root / ".claude/agents"; dst.mkdir(parents=True, exist_ok=True)
        for f in (self.root / "ledger/generated/agents").glob("*.md"): shutil.copy(f, dst / f.name)
    def execution(self, **kw):
        f = self.root / "bra.config.json"; c = json.loads(f.read_text())
        for k, v in kw.items():
            if k in ("mode", "max_parallel"): c["execution"][k] = v
            else: c["execution"]["passes"][k].update(v)
        f.write_text(json.dumps(c, ensure_ascii=False, indent=2)); return c
    def tearDown(self): shutil.rmtree(self.tmp)
    def cli(self, *args, expect=0):
        env = dict(os.environ, CLAUDE_PROJECT_DIR=str(self.root), BRA_NOW="2026-12-16T10:00:00+09:00")
        r = subprocess.run([sys.executable, str(BRA), "--project-dir", str(self.root), *args], capture_output=True, text=True, env=env)
        self.assertEqual(r.returncode, expect, f"{args}: {r.stdout} {r.stderr}")
        return json.loads(r.stdout) if r.stdout.strip() else {}
    def state(self): return json.loads((self.root / "ledger/state.json").read_text())
    def config(self, **kw):
        f = self.root / "bra.config.json"; c = json.loads(f.read_text()); c.update(kw)
        f.write_text(json.dumps(c, ensure_ascii=False, indent=2))
    def fake_llm(self, run_id, pack_ids):
        meta = self.state()["runs"][run_id]["packs"]
        for pid in pack_ids:
            pack = json.loads((self.root / f"ledger/runs/{run_id}/packs/{pid}.json").read_text())
            aid = meta[pid]["attempt_id"]
            if pack["kind"] == "cs":
                out = {"pack_id": pid, "attempt_id": aid, "judgments": [
                    {"candidate_key": i["candidate_key"], "evidence_anchor": i["evidence_anchor"],
                     "verdict": "supported", "reason": "引用が論点を支持する", "exception_found": False}
                    for i in pack["items"]]}
            elif pack["kind"] == "recheck":
                out = {"pack_id": pid, "attempt_id": aid, "finding_id": pack["finding_id"],
                       "verdict": self.recheck_verdict, "reason": "固定の模擬判定"}
            elif pack["kind"] == "audit":
                items = []
                if self.audit_item and any(x["anchor"] == "REQ-LIST#r001" for x in pack["fragments"]):
                    items.append({"kind": "missed", "issue": "承認期限の起算点が監査で疑わしい。",
                        "evidence": [{"anchor": "REQ-LIST#r001", "text": "承認期限は3営業日とする"}],
                        "related_ids": []})
                out = {"pack_id": pid, "attempt_id": aid, "items": items}
            else:
                findings = []
                if self.llm_finding and pack["pass"] == "1" and pack["key"] == "REQ-LIST":
                    findings.append({"category": getattr(self, "category", "曖昧"), "sub_tags": ["権限"], "impact_proposed": "high",
                        "confidence": "medium", "issue": self.issue,
                        "alternatives": ["課長が承認する", "部長が承認する"],
                        "evidence": [{"anchor": self.ev_anchor,
                                      "text": self.ev_text or ("存在しない引用文です" if self.bad_quote else "上長が承認する")}],
                        "search_scope": None})
                out = {"pack_id": pid, "attempt_id": aid, "findings": findings,
                       "examined_fragments": [x["fragment_id"] for x in pack["fragments"]]}
            d = self.root / f"ledger/runs/{run_id}/llm_out"; d.mkdir(parents=True, exist_ok=True)
            (d / f"{pid}-a{meta[pid]['attempts']}.json").write_text(json.dumps(out, ensure_ascii=False))
    def drain(self):
        while True:
            b = self.cli("next-batch")
            if not b["packs"]: return
            self.fake_llm(b["run_id"], b["packs"]); self.cli("accept-pack")
    def run_all(self, mode="analyze", *extra):
        self.cli("preflight", "--mode", mode); self.cli("intake")
        plan = self.cli("plan", "--mode", mode, *extra)
        self.drain(); self.cli("plan-cs"); self.drain()
        return plan, self.cli("finalize")
    def edit_doc(self, doc, old, new):
        f = self.root / f"input-store/inbox/{doc}.md"
        f.write_text(f.read_text().replace(old, new))

class TestFlow(Case):
    def test_01_initial(self):
        _, fin = self.run_all()
        cats = [e["category"] for e in self.state()["findings"]]
        self.assertGreaterEqual(fin["findings"], 4)  # missing ref, retired ref, gap, LLM
        self.assertIn("曖昧", cats)
        self.assertEqual(self.cli("validate")["objects_verified"], True)
    def test_02_issue_list_deterministic(self):
        self.run_all()
        a = self.cli("render", "--generated-at", "2026-12-16T11:00:00+09:00", "--as-of", "2026-12-16")
        first = (self.root / "ledger/issue-list.md").read_bytes()
        b = self.cli("render", "--generated-at", "2026-12-16T11:00:00+09:00", "--as-of", "2026-12-16")
        self.assertEqual(first, (self.root / "ledger/issue-list.md").read_bytes())
        self.assertEqual(a["render_id"], b["render_id"])
        for s in ("## 概要", "## 一覧表", "## 課題詳細", "## カバレッジと未確認範囲",
                  "## 再実行差分サマリ", "制約抵触は検査していない", "実トークン: 取得不可"):
            self.assertIn(s, first.decode())
    def fill(self, finding_id, action, impact="high", owner="業務担当", reason=""):
        f = self.root / "ledger/issue-list.md"; lines = f.read_text().splitlines(); on = False
        for i, line in enumerate(lines):
            if line.startswith(f"<!-- BRA:ENTRY id={finding_id} "): on = True; continue
            if on and line == "<!-- BRA:END -->": on = False
            if on:
                for k, v in (("action", action), ("impact", impact), ("owner_role", owner), ("reason", reason)):
                    if f"[{k}]:" in line: lines[i] = line.split(":", 1)[0] + ": " + v
        f.write_text("\n".join(lines) + "\n")
    def test_03_triage(self):
        self.run_all(); self.cli("render")
        fid = self.state()["findings"][0]["id"]; self.fill(fid, "確定")
        self.assertEqual(self.cli("import-entries")["applied"], 1)
        e = [x for x in self.state()["findings"] if x["id"] == fid][0]
        self.assertEqual((e["status"], e["impact"], e["owner_role"]), ("triaged", "high", "業務担当"))
    def test_04_validation_failure_stops_whole_import(self):
        self.run_all(); self.cli("render")
        ids = [e["id"] for e in self.state()["findings"]]
        self.fill(ids[0], "確定"); self.fill(ids[1], "却下", reason="")
        self.cli("import-entries", expect=1)
        self.assertTrue(all(e["status"] == "new" for e in self.state()["findings"]))
    def test_05_unchanged_rerun_zero_misses(self):
        self.run_all()  # immediately after the first run: no settling run
        est = (self.cli("intake"), self.cli("estimate"))[1]
        self.assertEqual(est["cache_misses"], 0, est)
        plan, fin = self.run_all("reanalyze")
        self.assertEqual(plan["cache_misses"], 0)
        self.assertEqual(fin["diff"]["new"], 0)
    def test_06_changed_doc_is_incremental(self):
        self.run_all()
        self.edit_doc("IF-LIST", "日次で", "毎時で"); self.cli("intake")
        est = self.cli("estimate")
        self.assertGreater(est["cache_misses"], 0); self.assertLess(est["cache_misses"], est["packs"])
    def test_07_budget_stop_and_resume_same_run(self):
        self.config(run_input_char_budget=1)
        self.cli("intake"); plan = self.cli("plan", "--mode", "analyze")
        out = self.cli("next-batch", expect=6)
        self.assertEqual(out["kind"], "budget")
        self.assertEqual(self.state()["findings"], [])  # partial results never enter the ledger
        self.config(run_input_char_budget=200000)
        b = self.cli("next-batch"); self.assertEqual(b["run_id"], plan["run_id"])
    def test_08_quote_verification_quarantines(self):
        self.bad_quote = True; _, fin = self.run_all()
        self.assertGreaterEqual(fin["quarantine"], 1)
        self.assertNotIn("曖昧", [e["category"] for e in self.state()["findings"]])
    def test_09_identity_candidate_needs_human(self):
        self.run_all()
        self.edit_doc("REQ-LIST", "上長が承認する。", "上長が承認する。代理は定めない。")
        self.issue = "承認する上長の範囲が特定できない。"
        _, fin = self.run_all("reanalyze")
        self.assertEqual(fin["diff"]["needs_judgment"], 1)
        self.cli("render")
        f = self.root / "ledger/issue-list.md"
        f.write_text(f.read_text().replace("- 判定 [decision]: ", "- 判定 [decision]: 同一"))
        self.assertEqual(self.cli("import-entries")["applied"], 1)
        self.assertEqual(self.state()["identity_candidates"][0]["status"], "same")
    def test_10_markdown_neutralisation(self):
        self.issue = "[x](https://example.invalid) <script>alert(1)</script> ![i](y) [r]: z <!-- BRA:END -->"
        self.run_all(); self.cli("render")
        t = (self.root / "ledger/issue-list.md").read_text()
        self.assertNotIn("](https", t); self.assertNotIn("<script>", t); self.assertNotIn("![", t)
    def test_11_model_unknown_never_reuses_cache(self):
        self.run_all()
        for pas in ("1", "2", "3", "CS", "AUDIT"): self.execution(**{pas: {"declared_actual_model": None}})
        self.cli("intake")
        self.assertEqual(self.cli("estimate")["cache_hits"], 0)
    def test_12_cache_contamination_not_reused(self):
        self.run_all()
        for f in (self.root / "input-store/cache").glob("*.json"):
            x = json.loads(f.read_text()); x["output"] = {"tampered": True}
            f.write_text(json.dumps(x, ensure_ascii=False))
        self.cli("intake"); self.assertEqual(self.cli("estimate")["cache_hits"], 0)
    def test_13_full_recheck(self):
        self.run_all(); _, fin = self.run_all("reanalyze", "--full")
        self.assertEqual(fin["diff"]["new"], 0)

class TestGuards(Case):
    def intake_spec(self):
        f = self.root / "input-store/inbox/intake.json"; return f, json.loads(f.read_text())
    def test_14_traversal_rejected(self):
        f, s = self.intake_spec(); s["documents"][0]["converted_file"] = "../outside.md"
        f.write_text(json.dumps(s, ensure_ascii=False)); self.cli("intake", expect=3)
    def test_15_symlink_rejected(self):
        target = self.root / "input-store/inbox/FLOW.md"; target.unlink()
        target.symlink_to(self.root / "input-store/inbox/REQ-LIST.md")
        self.cli("intake", expect=3)
    def test_16_lock(self):
        (self.root / "ledger").mkdir(exist_ok=True); (self.root / "ledger/.lock").write_text("{}")
        self.cli("intake", expect=4); self.cli("unlock", "--confirm-stale"); self.cli("intake")
    def test_17_corrupt_object_detected(self):
        self.cli("intake")
        obj = next((self.root / "input-store/objects").iterdir()); obj.write_bytes(b"tampered")
        self.cli("validate", expect=3)
    def test_18_unknown_config_key(self):
        self.config(ledger_dir="elsewhere"); self.cli("preflight", "--mode", "analyze", expect=2)
    def test_19_clarify_stops_unimplemented(self):
        out = self.cli("preflight", "--mode", "clarify", expect=5)
        self.assertEqual(out["kind"], "not_implemented")
    def test_20_deletion_stops(self):
        self.cli("intake")
        f, s = self.intake_spec(); s["documents"] = s["documents"][:-1]
        f.write_text(json.dumps(s, ensure_ascii=False)); self.cli("intake", expect=3)
    def test_21_unapproved_doc_class_fails_closed(self):
        f, s = self.intake_spec(); s["documents"][0]["doc_class"] = "secret-unapproved"
        f.write_text(json.dumps(s, ensure_ascii=False)); self.cli("intake", expect=5)
    def test_22_git_ignore_required(self):
        subprocess.run(["git", "init", "-q", str(self.root)], check=True)
        self.cli("preflight", "--mode", "analyze", expect=5)
        (self.root / ".gitignore").write_text("ledger/\ninput-store/\n")
        self.cli("preflight", "--mode", "analyze")
    def test_23_canonical_json(self):
        self.assertEqual(bra.cjson({"b": 1, "a": "か\u3099"}), bra.cjson({"a": "が", "b": 1}))
        with self.assertRaises(bra.Fail): bra.cjson({"x": 1.5})
        self.assertNotEqual(bra.hobj([1, 2]), bra.hobj([2, 1]))  # order is defined, not erased
    def test_24_frontmatter_restricted_subset(self):
        t = (SKILL / "SKILL.md").read_text(); fm = t.split("\n---\n", 1)[0]
        self.assertGreaterEqual(fm.count("Bash("), 1)
        self.assertNotIn("unlock", fm); self.assertNotIn("bra.py *)", fm)
        for banned in ("allowed-tools: Read", "Write", "Edit(", "Grep", "Glob"):
            self.assertNotIn(banned, fm)
    def test_25_originals_unchanged_and_content_identity(self):
        a = self.cli("intake")
        before = {f.name: f.read_bytes() for f in (self.root / "input-store/objects").iterdir()}
        f, s = self.intake_spec(); s["acquisition"]["acquired_at"] = "2026-12-17T09:00:00+09:00"
        f.write_text(json.dumps(s, ensure_ascii=False)); b = self.cli("intake")
        self.assertEqual(a["snapshot_id"], b["snapshot_id"])       # content identity
        self.assertNotEqual(a["acquisition_id"], b["acquisition_id"])  # acquisition occurrence
        self.assertEqual(before, {f.name: f.read_bytes() for f in (self.root / "input-store/objects").iterdir()})

class TestSubagents(Case):
    """Fixed inputs / simulated subagent outputs. Real Claude Code parallel
    launch, model effectiveness and permissions are NOT verified here."""
    def planned(self):
        self.cli("intake"); return self.cli("plan", "--mode", "analyze")
    def test_26_parallel_assignments_are_bounded_and_short(self):
        self.execution(max_parallel=2); self.planned()
        b = self.cli("next-batch")
        self.assertEqual(len(b["assignments"]), 2)
        self.assertEqual(len({a["pack_id"] for a in b["assignments"]}), 2)
        self.assertEqual(len({a["output_file"] for a in b["assignments"]}), 2)
        self.assertTrue(all(a["requested_model"] == "opus" for a in b["assignments"]))
        self.assertNotIn("上長が承認する", json.dumps(b, ensure_ascii=False))  # no pack text to main
    def test_27_no_double_execution(self):
        self.planned(); a = self.cli("next-batch"); b = self.cli("next-batch")
        self.assertEqual(b["packs"], [])  # in-flight packs count against the cap
        self.assertFalse(set(a["packs"]) & set(b["packs"]))
    def test_28_partial_failure_resumes_only_failed(self):
        self.planned(); b = self.cli("next-batch")
        self.fake_llm(b["run_id"], b["packs"][:-1])  # one simulated subagent produced nothing
        out = self.cli("accept-pack")
        self.assertEqual([x["reason"] for x in out["rejected"]], ["output_missing_still_issued"])
        m = self.state()["runs"][b["run_id"]]["packs"][b["packs"][-1]]
        self.cli("fail-attempt", "--pack-id", b["packs"][-1], "--attempt-id", m["attempt_id"],
                 "--reason", "output_missing")
        again = self.cli("next-batch")
        self.assertIn(b["packs"][-1], again["packs"])
        self.assertFalse(set(b["packs"][:-1]) & set(again["packs"]))
    def test_29_agent_definitions_opus_read_write_only(self):
        for f in sorted((self.root / ".claude/agents").glob("*.md")):
            t = f.read_text(); self.assertIn("tools: Read, Write", t)
            self.assertIn("model: opus", t); self.assertNotIn("Bash", t.split("---")[1])
            self.assertNotIn("effort:", t)  # default effort is the starting point
    def test_30_sonnet_and_effort_need_justification(self):
        self.execution(**{"1": {"requested_model": "sonnet"}})
        self.cli("preflight", "--mode", "analyze", expect=2)
        self.execution(**{"1": {"requested_model": "opus", "effort": "high"}})
        self.cli("preflight", "--mode", "analyze", expect=2)
    def test_31_effort_change_invalidates_cache(self):
        self.run_all()
        self.execution(**{"1": {"effort": "high", "effort_reason": "架空テスト: 仕事の種類に基づく評価"}})
        self.install_agents()
        self.cli("intake"); est = self.cli("estimate")
        self.assertGreater(est["cache_misses"], 0); self.assertGreater(est["cache_hits"], 0)
    def test_32_substituted_model_recorded_not_as_opus(self):
        self.planned(); b = self.cli("next-batch"); pid = b["packs"][0]
        self.cli("record-actual-model", "--pack-id", pid, "--actual-model", "example-substituted-model",
                 "--provider", "example-provider", "--source", "allowlist-warning")
        self.fake_llm(b["run_id"], b["packs"]); self.cli("accept-pack")
        run = self.state()["runs"][b["run_id"]]
        self.assertEqual(run["packs"][pid]["actual_model"]["id"], "example-substituted-model")
        keys = [json.loads(f.read_text())["key_parts"] for f in (self.root / "input-store/cache").glob("*.json")]
        self.assertTrue(any(k["pack_id"] == pid and k["actual_model"]["id"] == "example-substituted-model"
                            and k["requested_model"] == "opus" for k in keys))
        self.assertEqual(self.state()["findings"], [])  # subagents never write the ledger
    def test_33_main_batch_is_explicit_fallback_only(self):
        shutil.rmtree(self.root / ".claude")
        self.cli("preflight", "--mode", "analyze", expect=5)  # subagents default: precondition
        self.execution(mode="main_batch")
        self.assertEqual(self.cli("preflight", "--mode", "analyze")["execution"]["mode"], "main_batch")

class TestFixCycle1(Case):
    def spec(self):
        x = self.root / "input-store/inbox/intake.json"; return x, json.loads(x.read_text())
    def test_34_symlink_subdirectories_refused(self):
        outside = Path(self.tmp) / "outside"; outside.mkdir()
        (self.root / "input-store/objects").symlink_to(outside)
        self.cli("intake", expect=3); self.assertEqual(list(outside.iterdir()), [])
    def test_35_unapproved_out_of_scope_and_auxiliary_and_locator(self):
        x, c = self.spec(); c["documents"][0]["doc_class"] = "secret-unapproved"
        c["documents"][0]["scope"] = "out_of_scope"; c["documents"][0]["scope_reason"] = "対象外"
        x.write_text(json.dumps(c, ensure_ascii=False)); self.cli("intake", expect=5)
    def test_36_adapter_contract_excel_locators(self):
        x, c = self.spec(); d = c["documents"][0]; d["source_format"] = "excel"
        d["locators"] = {a: {"sheet": "要件", "cell_range": "A1:C3"} for a in d["locators"]}
        d["unsupported"] = ["非表示シート1件は未対応として記録"]
        x.write_text(json.dumps(c, ensure_ascii=False)); self.cli("intake")
        d["locators"] = {a: {"sheet": "要件"} for a in d["locators"]}
        x.write_text(json.dumps(c, ensure_ascii=False)); self.cli("intake", expect=3)
    def test_37_pack_outside_quote_quarantined(self):
        self.ev_anchor = "FLOW#f001"
        flow = (self.root / "input-store/inbox/FLOW.md").read_text()
        self.ev_text = [x for x in flow.splitlines() if x and not x.startswith(("#", "<"))][0][:20]
        _, fin = self.run_all(); self.assertGreaterEqual(fin["quarantine"], 1)
        self.assertNotIn("曖昧", [e["category"] for e in self.state()["findings"]])
    def test_38_type_invalid_llm_and_exact_quote(self):
        self.assertIsNone(bra.quote_kind("承認しない5", "承認|しない -5"))
        self.issue = 123; _, fin = self.run_all()  # quarantined, no traceback
        self.assertGreaterEqual(fin["quarantine"], 1)
    def test_39_failed_not_reissued_and_cumulative_budget(self):
        self.execution(max_parallel=1); self.cli("intake"); self.cli("plan", "--mode", "analyze")
        pid = None; chars = 0
        for _ in range(3):
            b = self.cli("next-batch"); pid = b["packs"][0]; chars = b["issued_chars"]
            m = self.state()["runs"][b["run_id"]]["packs"][pid]
            self.cli("fail-attempt", "--pack-id", pid, "--attempt-id", m["attempt_id"])
        b = self.cli("next-batch"); self.assertNotIn(pid, b["packs"]); self.assertGreater(b["issued_chars"], chars)
        self.assertEqual(self.cli("status")["active_run"]["packs"].get("failed"), 1)
    def test_40_active_run_blocks_intake_and_abandon(self):
        self.cli("intake"); self.cli("plan", "--mode", "analyze")
        self.cli("intake", expect=5); self.cli("plan", "--mode", "analyze", "--full", expect=5)
        self.cli("abandon-run"); self.cli("intake")
    def test_41_git_subdir_and_negation(self):
        subprocess.run(["git", "init", "-q", self.tmp], check=True)
        (Path(self.tmp) / ".gitignore").write_text("proj/ledger/*\n!proj/ledger/state.json\nproj/input-store/\n")
        self.cli("preflight", "--mode", "analyze", expect=5)
        (Path(self.tmp) / ".gitignore").write_text("proj/ledger/\nproj/input-store/\n")
        self.cli("preflight", "--mode", "analyze")
    def test_42_config_and_render_injection(self):
        self.config(input_store_dir="."); self.cli("preflight", "--mode", "analyze", expect=2)
        self.config(input_store_dir="input-store", allowed_doc_classes="approved-internal")
        self.cli("preflight", "--mode", "analyze", expect=2)
    def test_43_effective_effort_unknown_no_reuse_and_triggers(self):
        self.run_all()
        for pas in ("1", "2", "3", "CS", "AUDIT"):
            self.execution(**{pas: {"declared_effective_effort": None}})
        self.cli("intake"); est = self.cli("estimate")
        self.assertEqual(est["cache_hits"], 0); self.assertIn("skill_config_or_model_changed", est["full_triggers"])
        self.assertEqual(est["cs_packs"], "unknown_until_analysis")
        self.assertGreaterEqual(est["planned_input_chars_full_rerun"], est["planned_input_chars_misses"])
    def test_44_output_verification_tampering(self):
        self.run_all(); self.cli("render")
        x = self.root / "ledger/issue-list.md"; good = x.read_text()
        fid = self.state()["findings"][0]["id"]
        for bad in (good.replace(f'<a id="{fid}"></a>', "", 1),
                    good.replace("ledger_revision:", "ledger_revision: 999 #", 1),
                    good + "\n<!-- BRA:ENTRY id=BRA-9999 kind=triage base=00000000 -->\n",
                    good.replace("検査可能断片", "検査可能断片 999 / 検査不能（取り込み欠落） 0 #", 1),
                    good + "\n<script>alert(1)</script>\n",
                    good.replace("| new |", "| resolved |", 1)):
            x.write_text(bad); self.cli("verify-output", expect=1)
        x.write_text(good); self.cli("verify-output")
        self.cli("render", "--generated-at", "2026-01-01\n# 偽", expect=2)
        self.assertEqual(x.read_text(), good)  # previous normal output untouched
    def test_45_semantic_audit_candidates_not_auto_applied(self):
        self.run_all(); before = json.dumps(self.state()["findings"], sort_keys=True)
        self.audit_item = True; self.cli("render")
        plan = self.cli("plan-audit", "--scope", "full"); self.drain()
        fin = self.cli("finalize-audit"); self.assertEqual(fin["audit_candidates_added"], 1)
        self.assertEqual(json.dumps(self.state()["findings"], sort_keys=True), before)
        self.cli("render"); t = (self.root / "ledger/issue-list.md").read_text()
        self.assertIn("監査候補 AUD-", t); self.assertIn("意味的独立監査: 実施済み", t)
        self.cli("verify-output")
        self.assertEqual(self.cli("plan-audit", "--scope", "full")["status"], "already_audited")
    def test_46_audit_sample_and_budget(self):
        self.run_all(); self.config(audit_sample_fragments=2, run_input_char_budget=1)
        plan = self.cli("plan-audit", "--scope", "sample")
        self.assertEqual(plan["audited_fragments"], 2); self.assertIn("does not claim coverage", plan["note"])
        self.cli("next-batch", expect=6)
    def test_47_human_resolution_and_csv_formula(self):
        self.issue = "=2+2 上長が決まらない。"; self.run_all(); self.cli("render")
        self.cli("export-csv")
        self.assertIn("'=2+2", (self.root / "ledger/generated/findings.csv").read_text())
        e = [x for x in self.state()["findings"] if x["category"] == "曖昧"][0]
        TestFlow.fill(self, e["id"], "解消確定", reason="更新資料で確認した")
        self.cli("import-entries")
        self.assertEqual([x for x in self.state()["findings"] if x["id"] == e["id"]][0]["status"], "resolved")
    def test_48_definition_grammar(self):
        self.edit_doc("REQ-LIST", "旧要件 R-050 の扱いに従う。",
                      "旧要件 R-050 の扱いに従う。\n## R-004：追加\nR-005 行頭定義\n- R-006: 箇条書き\nR-004 と R-005 と R-006 を参照。")
        self.cli("intake"); self.cli("plan", "--mode", "analyze")
        issues = " ".join(x["issue"] for r in self.state()["runs"].values() for x in r["deterministic"])
        for i in ("R-004", "R-005", "R-006"): self.assertNotIn(f"参照先ID {i}", issues)
    def test_49_pack_tamper_and_late_model_record(self):
        self.cli("intake"); self.cli("plan", "--mode", "analyze"); b = self.cli("next-batch")
        pid = b["packs"][0]; self.fake_llm(b["run_id"], b["packs"])
        x = self.root / f"ledger/runs/{b['run_id']}/packs/{pid}.json"
        c = json.loads(x.read_text()); c["key"] = "tampered"; x.write_text(json.dumps(c, ensure_ascii=False))
        self.cli("accept-pack", expect=3)
    def test_50_identity_candidate_not_duplicated(self):
        self.run_all()
        self.edit_doc("REQ-LIST", "上長が承認する。", "上長が承認する。代理は定めない。")
        self.issue = "承認する上長の範囲が特定できない。"
        self.run_all("reanalyze"); self.run_all("reanalyze")
        self.assertEqual(sum(c["status"] == "pending" for c in self.state()["identity_candidates"]), 1)

class TestFixCycle2(Case):
    def spec(self):
        x = self.root / "input-store/inbox/intake.json"; return x, json.loads(x.read_text())
    def save(self, x, c): x.write_text(json.dumps(c, ensure_ascii=False))
    def recompute_render_id(self, text):
        import re as _re
        m = _re.search(r"```bra-meta\n(.*?)\n```\n", text, _re.S)
        meta = dict(_re.findall(r"^(\w+): (.+)$", m.group(1), _re.M))
        body = text.replace(m.group(0) + "\n", "", 1)
        rid = bra.hobj({"body": body, "as_of": meta["as_of"], "generated_at": meta["generated_at"],
                        "revision": int(meta["ledger_revision"]),
                        "entries_digest": meta["entries_digest"]})[:16]
        return _re.sub(r"^render_id: .+$", f"render_id: {rid}", text, flags=_re.M)
    def test_51_locators_gaps_and_adversarial_reconciliation(self):
        x, c = self.spec(); d = c["documents"][0]; d["source_format"] = "excel"
        d["locators"] = {a: {"sheet": "要件シート", "cell_range": "B2:D5"} for a in d["locators"]}
        d["unsupported"] = ["非表示シートは未変換として記録"]
        d["attachments"] = [{"id": "att-1", "file": None, "status": "missing",
                             "reason": "添付ファイルが取得できていない"}]
        self.save(x, c); self.run_all()
        self.audit_item = True; self.cli("render")
        self.cli("plan-audit", "--scope", "full"); self.drain(); self.cli("finalize-audit")
        self.cli("render")
        f = self.root / "ledger/issue-list.md"; good = f.read_text()
        for want in ("excel cell_range=", "要件シート", "非表示シートは未変換として記録",
                     "添付ファイルが取得できていない", "パックをまたぐ重複・同一性は見えない"):
            self.assertIn(want, good)
        self.cli("verify-output")
        variants = [
            good.replace("- ゲート: 不通過", "- ゲート: 通過", 1),
            good.replace("上長が承認する", "部長が承認する", 1),
            good.replace("変換欠落・未対応・欠落添付 2件", "変換欠落・未対応・欠落添付 0件", 1),
            good + "\n結論: 全て問題なく通過である。\n",
            good.replace("機械判定: 不通過", "機械判定: 通過", 1),
            good.replace("要件シート", "別シート", 1),
            good.replace("出典版 v1.0", "出典版 v9.9", 1),
            good.replace("監査で疑わしい", "監査で問題ない", 1),
            good.replace("- new:", "- new: 0件 #", 1),
            good.replace("非表示シートは未変換として記録", "なし", 1),
        ]
        for bad in variants:
            self.assertNotEqual(bad, good)
            f.write_text(self.recompute_render_id(bad))  # self-hash is not evidence
            self.cli("verify-output", expect=1)
        f.write_text(good); self.cli("verify-output")
    def test_52_snapshot_identity_whole_record(self):
        seen = {self.cli("intake")["snapshot_id"]}
        def mutate(fn):
            x, c = self.spec(); fn(c["documents"][0]); self.save(x, c)
            out = self.cli("intake")
            self.assertTrue(out["changed"]); self.assertNotIn(out["snapshot_id"], seen)
            seen.add(out["snapshot_id"])
        mutate(lambda d: d.update(unsupported=["未対応を1件追加"]))
        mutate(lambda d: d.update(source_version="v1.1"))
        mutate(lambda d: d["locators"].update({a: {"file": "REQ-LIST.original.txt",
               "heading_or_lines": "修正済み見出し"} for a in d["locators"]}))
        mutate(lambda d: d.update(attachments=[{"id": "att-1", "file": None,
               "status": "missing", "reason": "未取得"}]))
        mutate(lambda d: d.update(original_encoding="utf-8-sig"))
        x, c = self.spec(); c["acquisition"]["acquired_at"] = "2026-12-18T09:00:00+09:00"
        self.save(x, c); self.assertFalse(self.cli("intake")["changed"])  # time only
    def test_53_locator_allowlist_and_contract_secrets(self):
        ok = {"excel": {"sheet": "要件", "cell_range": "A1:C3"}, "ppt": {"slide": 3, "shape": "図形1"},
              "md": {"file": "docs/a.md", "heading_or_lines": "見出し"},
              "confluence": {"page_id": "12345", "page_version": 4, "heading": "概要"},
              "word": {"paragraph": 12}, "pdf": {"page": 2}, "other": {"locator": "項目1"}}
        for fmt, v in ok.items(): self.assertTrue(bra.locator_ok(fmt, v), fmt)
        for fmt, v in (("excel", {"sheet": "要件", "cell_range": "だいたい上"}),
                       ("ppt", {"slide": 0, "shape": "x"}), ("pdf", {"page": -1}),
                       ("confluence", {"page_id": "1", "page_version": -2, "heading": "h"}),
                       ("md", {"file": "../a.md", "heading_or_lines": "h"}),
                       ("excel", {"sheet": "s", "cell_range": "A1", "extra": "x"})):
            self.assertFalse(bra.locator_ok(fmt, v), (fmt, v))
        secret_url = "https" + "://example.invalid/x?" + "tok" + "en=dummy"
        for fn in (lambda d: d["locators"].update({a: {"page_id": "1", "page_version": 1,
                       "heading": "h", "url": secret_url} for a in d["locators"]})
                       or d.update(source_format="confluence"),
                   lambda d: d.update(unsupported=["取得元 " + secret_url]),
                   lambda d: d.update(source_version=secret_url)):
            x, c = self.spec(); keep = json.loads(json.dumps(c)); fn(c["documents"][0])
            self.save(x, c); self.cli("intake", expect=3); self.save(x, keep)
        self.cli("intake")  # legitimate path still works
    def test_54_stale_snapshot_blocks_audit_and_warns(self):
        self.run_all()
        self.edit_doc("REQ-LIST", "上長が承認する。", "課長が承認する。"); self.cli("intake")
        self.cli("plan-audit", "--scope", "full", expect=5)
        out = self.cli("render"); self.assertTrue(out["stale_snapshot"])
        self.assertIn("陳腐化", (self.root / "ledger/issue-list.md").read_text())
        self.assertTrue(self.cli("status")["stale_snapshot"])
        self.cli("verify-output")
    def test_55_already_audited_branch_and_docs(self):
        skill = (SKILL / "SKILL.md").read_text()
        self.assertIn("already_audited", skill); self.assertIn("render", skill)
        self.assertNotIn("fail-attempt *)", skill)  # not pre-approved (C2-S05)
        self.assertIn('"attempt_id"', (SKILL / "reference/analyze-procedure.md").read_text()
                      .split("支持確認")[1])
        self.assertIn("判断待ち4件", (PATTERN / "README.md").read_text())
    def test_56_constraint_category_unimplemented(self):
        self.category = "制約抵触"; _, fin = self.run_all()
        self.assertGreaterEqual(fin["quarantine"], 1)
        self.assertNotIn("制約抵触", [e["category"] for e in self.state()["findings"]])
        self.assertIn("制約抵触は検査していない", (PATTERN / "README.md").read_text())
    def test_57_resource_limits_csv_and_state_enums(self):
        pack = {"pack_id": "x", "kind": "analysis", "fragments": []}
        err, _, _ = bra.validate_pack_output(None, {}, pack,
            {"pack_id": "x", "findings": [{}] * 1001, "examined_fragments": []})
        self.assertEqual(err, "resource_limit")
        pack = {"pack_id": "x", "kind": "audit", "fragments": [], "findings": []}
        self.assertEqual(bra.validate_pack_output(None, {}, pack,
            {"pack_id": "x", "items": [{}] * 1001})[0], "resource_limit")
        self.run_all(); out = self.cli("export-csv")
        self.assertEqual(out["output_verification"], "passed")
        self.assertIn("locators", (self.root / "ledger/generated/findings.csv").read_text())
        f = self.root / "ledger/state.json"; s = json.loads(f.read_text())
        s["findings"][0]["status"] = "bogus"; f.write_text(json.dumps(s, ensure_ascii=False))
        self.cli("validate", expect=3)

class TestFixCycle3(Case):
    def spec(self):
        x = self.root / "input-store/inbox/intake.json"; return x, json.loads(x.read_text())
    def save(self, x, c): x.write_text(json.dumps(c, ensure_ascii=False))
    def verify_with_generator(self, transform):
        """Swap the generator: the exact comparison then agrees with the
        dropped text, so only the structural field checks can catch it."""
        p = bra.P(str(self.root)); state = bra.load_state(p); orig = bra.render_text
        def patched(*a, **k):
            t, rid, entries = orig(*a, **k); return transform(t), rid, entries
        bra.render_text = patched
        try:
            text = bra.render_text(p, state, "2026-12-16T11:00:00+09:00", "2026-12-16")[0]
            return bra.verify_output_text(p, state, text)
        finally:
            bra.render_text = orig
    def test_58_zero_findings_renders_and_audits(self):  # C3-M01
        self.edit_doc("REQ-LIST", "R-999", "R-001"); self.edit_doc("REQ-LIST", "R-050", "R-001")
        self.edit_doc("FLOW", "<!-- INGEST-GAP: figure, slide 7, 図形が重なり読み取れない -->\n", "")
        self.llm_finding = False
        _, fin = self.run_all(); self.assertEqual(fin["findings"], 0, fin)
        self.cli("render")  # the most important normal case for the gate
        t = (self.root / "ledger/issue-list.md").read_text()
        self.assertIn("- Clarifyは未実装（MVP2c）。質問は生成していない。", t)
        self.assertIn("機械判定のみ（承認ではない）", t)
        self.cli("verify-output")
        self.cli("plan-audit", "--scope", "full"); self.drain(); self.cli("finalize-audit")
        self.cli("render"); self.cli("verify-output")
        self.assertEqual(self.cli("export-csv")["rows"], 0)
    def test_59_free_text_marker_words_are_not_structure(self):  # C3-M01, whole class
        x, c = self.spec()
        c["documents"][0]["unsupported"] = ["陳腐化した非表示シートと警告（陳腐化）の注記は未変換"]
        self.save(x, c)
        self.issue = ("資料の陳腐化を検知する条件と - 警告（陳腐化）: の出し方、"
                      "Clarifyは未実装、カバレッジ④・非機能⑤は未実装、制約抵触は検査していない、"
                      "抑制の記入・適用は未実装、ゲート承認の記入・適用は未実装、一括記入は未実装、"
                      "代替解釈: の扱いが未決。")
        self.run_all(); out = self.cli("render")
        self.assertFalse(out["stale_snapshot"]); self.cli("verify-output")
        # and the same free text cannot SATISFY a dropped fixed line
        errs = self.verify_with_generator(lambda t: "\n".join(
            y for y in t.splitlines()
            if y != "- Clarifyは未実装（MVP2c）。質問は生成していない。") + "\n")
        self.assertIn("unimplemented:clarify", errs)
        errs = self.verify_with_generator(lambda t: t.replace(
            "## 概要\n", "## 概要\n\n- 警告（陳腐化）: 偽の警告\n", 1))
        self.assertIn("stale", errs)
    def test_60_locator_correction_reaches_undetected_continuing(self):  # C3-M02
        self.run_all()
        fid = [e["id"] for e in self.state()["findings"] if e["category"] == "曖昧"][0]
        x, c = self.spec()
        c["documents"][0]["locators"]["REQ-LIST#r001"]["heading_or_lines"] = "r001-corrected"
        self.save(x, c)
        self.llm_finding = False  # the LLM does NOT re-detect it this run
        _, fin = self.run_all("reanalyze")
        self.assertGreaterEqual(fin["diff"]["continuing"], 1)
        e = [y for y in self.state()["findings"] if y["id"] == fid][0]
        self.assertEqual(e["sources"][0]["locator"]["heading_or_lines"], "r001-corrected")
        self.cli("render"); self.cli("verify-output")
        self.assertIn("r001\\-corrected", (self.root / "ledger/issue-list.md").read_text())
        self.cli("export-csv")
        self.assertIn("r001-corrected", (self.root / "ledger/generated/findings.csv").read_text())
        # a generator emitting the ledger's old copy fails against the snapshot
        errs = self.verify_with_generator(
            lambda t: t.replace("heading_or_lines=r001\\-corrected", "heading_or_lines=r001"))
        self.assertTrue(any(y.startswith("locator:") for y in errs), errs)
        # per-anchor refresh: present anchors update, absent ones keep history
        smap = {"A#a": {"anchor": "A#a", "locator": {"x": 2}}}
        got = bra.refresh_sources([{"anchor": "A#a", "locator": {"x": 1}},
                                   {"anchor": "A#gone", "locator": {"x": 1}}], smap)
        self.assertEqual([y["locator"]["x"] for y in got], [2, 1])
    def test_61_generator_drops_enumerated_fields(self):  # C3-S01/S05
        self.run_all()
        self.edit_doc("REQ-LIST", "上長が承認する。", "上長が承認する。代理は定めない。")
        self.issue = "承認する上長の範囲が特定できない。"
        self.run_all("reanalyze")
        self.audit_item = True; self.cli("render")
        self.cli("plan-audit", "--scope", "full"); self.drain(); self.cli("finalize-audit")
        self.cli("render")
        t = (self.root / "ledger/issue-list.md").read_text()
        self.assertEqual(t.count("- 対象snapshot: "), 2)  # identity + audit (C3-S05)
        self.assertIn("資料ごとの理由は「カバレッジと未確認範囲」節に列挙する", t)  # C3-S04
        def drop_in(heading, prefix):
            def fn(text):
                head, sep, tail = text.partition(heading)
                return head + sep + "\n".join(
                    y for y in tail.splitlines() if not y.startswith(prefix)) + "\n"
            return fn
        cases = [
            (lambda t: "\n".join(y for y in t.splitlines() if " / 確信度 " not in y) + "\n",
             "finding:"),  # confidence + owner header
            (lambda t: "\n".join(y for y in t.splitlines()
                                 if not y.startswith("代替解釈: ")) + "\n", "finding:"),
            (drop_in("## 独立監査候補", "- 出典 "), "audit_candidates"),
            (drop_in("## 独立監査候補", "- 対象snapshot: "), "audit_candidates"),
            (lambda t: t.split("## 独立監査候補")[0].replace(
                "- 出典 REQ\\-LIST\\#r001 / md file=", "- 出典 REQ\\-LIST\\#r001 / md x=", 1)
                + "## 独立監査候補" + t.split("## 独立監査候補", 1)[1], "locator:"),
        ]
        for transform, label in cases:
            errs = self.verify_with_generator(transform)
            self.assertTrue(any(y.startswith(label) for y in errs), (label, errs))
        # identity source line, dropped only from the diff section
        def drop_identity_source(text):
            head, sep, rest = text.partition("## 再実行差分サマリ")
            mid, sep2, tail = rest.partition("## 独立監査候補")
            mid = "\n".join(y for y in mid.splitlines() if not y.startswith("- 出典 ")) + "\n"
            return head + sep + mid + sep2 + tail
        self.assertIn("identity", self.verify_with_generator(drop_identity_source))
    def test_62_credential_shapes_locator_bounds_and_acquisition(self):  # C3-M03/S03/S05
        z, a = "0" * 40, "A" * 40
        fictional = [  # invented shapes only, built at run time; no real secret
            "session" + "_id=" + z[:16], "JSESSIONID=" + z[:16], "csrf_token: " + z[:12],
            '"tok' + 'en": "' + z[:12] + '"', "gh" + "p_" + a[:36], "AK" + "IA" + z[:16],
            "//example.invalid/path", "C" + ":/Users/x/a.md", "xox" + "b-" + z[:14],
            "sk-" + a[:24], "glpat-" + a[:20], "AIza" + a[:24],
            ".".join(["eyJ" + a[:10], "B" * 10, "C" * 10]), "Basic " + a[:16],
            "https" + "://example.invalid/x?tok" + "en=" + z[:8]]
        for v in fictional:
            self.assertTrue(bra.unsafe_contract_text("未対応の理由 " + v), v[:12])
        for v in ("v1.0", "要件シート", "manual-drop:REQ-LIST", "approved-internal", z[:64],
                  "非表示シートは未変換", "A/Bの比較", "authoritative: unknown",
                  "r001-corrected", "docs/a.md", "認証方式は未決", "陳腐化の条件"):
            self.assertFalse(bra.unsafe_contract_text(v), v)
        self.assertFalse(bra.opaque("gh" + "p_" + a[:36]))  # config refs too
        for v in fictional[:1] + fictional[4:7]:  # the four reproduced cases, end to end
            x, c = self.spec(); keep = json.loads(json.dumps(c))
            c["documents"][0]["unsupported"] = ["理由 " + v]
            self.save(x, c); self.cli("intake", expect=3); self.save(x, keep)
        self.assertFalse(bra.locator_ok("md", {"file": "C" + ":/x.md", "heading_or_lines": "h"}))
        self.assertFalse(bra.locator_ok("md", {"file": "C" + ":x.md", "heading_or_lines": "h"}))
        self.assertFalse(bra.locator_ok("excel", {"sheet": "s", "cell_range": "A" + "9" * 500}))
        self.assertFalse(bra.locator_ok("excel", {"sheet": "s", "cell_range": "A1048577"}))
        self.assertFalse(bra.locator_ok("excel", {"sheet": "s", "cell_range": "XFE1"}))
        self.assertTrue(bra.locator_ok("excel", {"sheet": "s", "cell_range": "XFD1048576"}))
        for fn in (lambda d: d.update(attachments=[
                       {"id": "att-1", "file": None, "status": "missing", "reason": "未取得"},
                       {"id": "att-1", "file": None, "status": "missing", "reason": "未取得"}]),
                   lambda d: d.update(audience=["業務担当"] * 101)):
            x, c = self.spec(); keep = json.loads(json.dumps(c)); fn(c["documents"][0])
            self.save(x, c); self.cli("intake", expect=3); self.save(x, keep)
        first = self.cli("intake")  # legitimate path still works
        x, c = self.spec(); c["acquisition"]["acquired_by_role"] = "別の担当"; self.save(x, c)
        second = self.cli("intake")  # acquisition record only: same snapshot (C3-S05)
        self.assertFalse(second["changed"])
        self.assertEqual(first["snapshot_id"], second["snapshot_id"])
        self.assertNotEqual(first["acquisition_id"], second["acquisition_id"])


if __name__ == "__main__":
    unittest.main()
