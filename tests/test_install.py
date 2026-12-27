import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

import install
from scripts import projects, routing


class Installation(unittest.TestCase):
    def setUp(self):
        root = self.enterContext(tempfile.TemporaryDirectory(prefix="portable smoke "))
        self.home = Path(root) / "新用户"
        self.codex = self.home / "custom codex"
        self.skill = self.codex / "skills/orchestrator"
        self.enterContext(patch.object(routing, "STATE", self.home / "bindings"))

    def test_repeat_and_run_from_another_directory(self):
        first = install.install(self.home, self.codex)
        self.assertFalse(first["unchanged"])
        self.assertTrue(install.install(self.home, self.codex)["unchanged"])
        runtime = json.loads(Path(first["runtime"]).read_bytes())
        self.assertEqual(Path(runtime["skill"]), self.skill)
        env = dict(os.environ, HOME=str(self.home), USERPROFILE=str(self.home),
                   LOCALAPPDATA=str(self.home / "local"), ORCA_USER_DATA_PATH=str(self.home / "data"))
        result = subprocess.run([runtime["python"], "-I", "-B", "-S", "-X", "utf8",
                                 str(self.skill / "scripts/routing.py"), "status", "--project-id", "sample"],
                                cwd=self.home, env=env, capture_output=True, check=True)
        data = json.loads(result.stdout)
        self.assertIsNone(data["binding"])
        self.assertEqual(data["coordinator"], "Codex")
        self.assertIsNone(data["usage"]["flash"].get("weekly"))

    def test_refuse_different_skill_and_preserve_on_upgrade(self):
        self.skill.mkdir(parents=True)
        (self.skill / "SKILL.md").write_bytes(b"previous skill")
        with self.assertRaises(ValueError):
            install.install(self.home, self.codex)
        self.assertEqual((self.skill / "SKILL.md").read_bytes(), b"previous skill")
        result = install.install(self.home, self.codex, upgrade=True)
        self.assertEqual((Path(result["backup"]) / "SKILL.md").read_bytes(), b"previous skill")

    def test_local_only_and_idempotent(self):
        rows = [dict(repoId=k, hostId=host, setupState=state) for k, host, state in (
            ("old", "local", "ready"), ("new", "local", "ready"), ("new", "local", "ready"),
            ("remote", "ssh:other", "ready"), ("unready", "local", "error"))]
        old = routing.bind("old", {"flash": {"weekly": 12}})
        self.assertEqual(projects.audit(rows)["unbound"], 1)
        with patch.object(routing, "readings", return_value={"helium": {"weekly": 4}}) as read:
            self.assertEqual(projects.audit(rows, apply=True)["assistants"], {"flash": 1, "helium": 1})
            self.assertEqual(projects.audit(rows, apply=True)["already_bound"], 2)
            read.assert_called_once()
        self.assertEqual(old, routing.saved(routing.location("old")))
        self.assertEqual(len(list(routing.STATE.iterdir())), 2)

    def test_no_usage_creates_no_bindings(self):
        with patch.object(routing, "readings", return_value={}), self.assertRaises(ValueError):
            projects.audit([dict(repoId="new", hostId="local", setupState="ready")], apply=True)
        self.assertFalse(routing.STATE.exists())
