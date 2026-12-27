import json
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from scripts import routing, helium


def usage(flash, gemini):
    return {"flash": {"weekly": flash}, "helium": {"weekly": gemini}}


class Projects(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.enterContext(patch.object(routing, "STATE", Path(directory.name)))

    def test_worktree_and_panel_ids_share_one_binding_across_resets(self):
        first = routing.bind("repo:one", usage(65, 4))
        self.assertEqual(first["assistant"], "helium")
        with patch.object(routing, "readings", side_effect=AssertionError("must not query again")):
            self.assertEqual(routing.bind("one"), first)
        self.assertEqual(routing.bind("one", usage(0, 99)), first)
        self.assertEqual(routing.bind("two", usage(0, 99))["assistant"], "flash")
        self.assertEqual(len(list(routing.STATE.iterdir())), 2)

    def test_refresh_does_not_bind_or_reassign_on_exhaustion(self):
        with patch.object(routing, "readings", return_value=usage(100, 0)):
            self.assertIsNone(routing.status("one")["binding"])
            first = routing.bind("one", usage(1, 6))
            self.assertEqual(routing.status("one")["binding"], first)
            self.assertEqual(routing.bind("one")["assistant"], "flash")

    def test_parallel_first_use_has_one_winner(self):
        def start(i):
            return routing.bind("a", usage(i % 2, 1 - i % 2))
        with ThreadPoolExecutor(10) as threads:
            results = list(threads.map(start, range(40)))
        self.assertTrue(all(item == results[0] for item in results))
        self.assertEqual(list(routing.STATE.iterdir()), [routing.location("a")])

    def test_unknown_usage_then_retry_and_corrupt_record(self):
        with self.assertRaises(ValueError):
            routing.bind("a", usage(None, None))
        path = routing.location("a")
        self.assertFalse(path.exists())
        routing.bind("a", usage(80, 40))
        path.write_text("{}")
        with self.assertRaises(ValueError):
            routing.bind("a", usage(0, 90))
        self.assertEqual(path.read_text(), "{}")

    def test_ambiguous_workspaces_resolve_to_one_project(self):
        candidates = [{"id": key, "hostId": "local"} for key in ("ws-1", "ws-2")]
        rows = [dict(row, repoId="repo-1") for row in candidates]
        rows.append({"id": "unrelated", "hostId": "local", "repoId": "other"})
        error = {"code": "selector_ambiguous", "data": {"workspaces": candidates}}
        with patch.dict(routing.os.environ, {"ORCA_CLI_COMMAND": "orca"}), \
                patch.object(routing.subprocess, "run") as run:
            run.side_effect = [
                routing.subprocess.CompletedProcess([], 1, json.dumps({"ok": False, "error": error})),
                routing.subprocess.CompletedProcess([], 0, json.dumps(
                    {"ok": True, "result": {"worktrees": rows}}))]
            self.assertEqual(routing.project_key(routing.STATE), "repo-1")
            self.assertEqual(run.call_args.args[0][1:3], ["worktree", "list"])

    def test_ambiguous_candidates_never_cross_projects_or_hosts(self):
        candidates = [{"id": key, "hostId": "local"} for key in ("ws-1", "ws-2")]
        rows = [dict(row, repoId="repo-1") for row in candidates]
        for invalid in (rows[:1], [rows[0], dict(rows[1], repoId="repo-2")],
                        [rows[0], dict(rows[1], hostId="remote")]):
            with self.assertRaises(ValueError):
                routing.common_repo(candidates, invalid)
        with self.assertRaises(ValueError):
            routing.common_repo([candidates[0], dict(candidates[1], hostId="remote")], rows)

    def test_orca_selects_cwd_not_focused_project(self):
        data = {"ok": True, "result": {"worktree": {
            "repoId": "r1", "projectId": "repo:r1", "hostId": "local", "id": "worktree-2"}}}
        with patch.dict(routing.os.environ, {"ORCA_CLI_COMMAND": "orca"}), \
                patch.object(routing.subprocess, "run") as run:
            run.return_value.stdout = json.dumps(data)
            key = routing.project_key(routing.STATE)
            self.assertEqual(run.call_args.kwargs["cwd"], routing.STATE)
            self.assertEqual(routing.location(key), routing.location("repo:r1"))
            run.return_value.stdout = '{"ok":false,"error":{"code":"runtime_unavailable"}}'
            with self.assertRaises(ValueError):
                routing.project_key(routing.STATE)


class Meters(unittest.TestCase):
    def test_gemini_remaining_becomes_used_and_other_groups_ignored(self):
        groups = [{"buckets": [
            {"id": "3p-weekly", "remaining_fraction": 0.12},
            {"id": "gemini-weekly", "remaining_fraction": 0.973},
            {"id": "gemini-5h", "remaining_fraction": 0.25}]}]
        data = {"command": {"data": {"groups": groups}}, "status": "SUCCESS"}
        row = routing.agy_readings(data, 100)
        self.assertEqual((row["weekly"], row["session"]), (2.7, 75.0))
        groups[0]["buckets"][1]["remaining_fraction"] = 1.2
        with self.assertRaises(ValueError):
            routing.agy_readings(data, 100)

    def test_current_local_week_only(self):
        series = {"local|opencode-go|default|weekly": {"points": [[1, 65, 100], [3, 23, 110]]},
                  "local|opencode-go|default|session": {"points": [[1, 100, 90]]},
                  "local|antigravity|default|gemini-weekly": {"points": [[2, 1, 100]]},
                  "local|antigravity|default|3p-weekly": {"points": [[4, 0, 110]]}}
        current = routing.orca_readings(series, 100)
        self.assertNotIn("weekly", current["helium"])
        self.assertEqual(current["flash"]["weekly"], 23)
        self.assertEqual(routing.choose(current), "flash")
        with self.assertRaises(ValueError):
            routing.choose(routing.orca_readings(series, 111))

    def test_uninstalled_is_skipped(self):
        rows = usage(5, 80)
        rows["flash"]["installed"] = False
        self.assertEqual(routing.choose(rows), "helium")


class GeminiProposal(unittest.TestCase):
    def stream(self, files, model=helium.MODEL, mode="strict", step="agent_response", status="SUCCESS"):
        init = {"event": "init", "conversation_id": "abc", "init": {"model": model, "permission_mode": mode}}
        update = {"event": "step_update", "step_update": {"step_type": step, "conversation_id": "abc"}}
        result = {"event": "result", "result": {
            "conversation_id": "abc", "status": status, "num_turns": 1,
            "structured_output": {"report": "ok", "edits": [{"path": p, "text": "中文"} for p in files]}}}
        return "\n".join(map(json.dumps, [init, update, result]))

    def test_only_allowed_unique_edits(self):
        sid, report, edits = helium.parse(self.stream(["x"]), ["x"])
        self.assertEqual((sid, report, edits["x"].decode()), ("abc", "ok", "中文"))
        for names in [["../x"], ["x", "x"], ["read_only"]]:
            with self.assertRaises(ValueError):
                helium.parse(self.stream(names), ["x"])

    def test_wrong_model_permissions_tool_or_outcome_rejected(self):
        for kwargs in ({"model": "other"}, {"mode": "auto"}, {"step": "run_command"}, {"status": "ERROR"}):
            with self.assertRaises(ValueError):
                helium.parse(self.stream([], **kwargs), [])
