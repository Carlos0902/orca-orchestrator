"""Audit local Orca project bindings. --apply initializes missing ones only."""
import argparse
import json
import os
import shutil
import subprocess
import sys

if __package__:
    from . import routing
else:
    import routing


def projects():
    exe = os.getenv("ORCA_CLI_COMMAND") or shutil.which(
        "orca-ide" if sys.platform.startswith("linux") else "orca")
    if not exe:
        raise ValueError("No Orca CLI. Open an Orca terminal or set ORCA_CLI_COMMAND.")
    proc = subprocess.run(
        [exe, "project", "setups", "--host", "local", "--environment", "local", "--json"],
        capture_output=True, timeout=30, creationflags=routing.HIDDEN)
    data = json.loads(proc.stdout)
    if not data.get("ok") or data["result"].get("truncated"):
        raise ValueError("Cannot obtain a complete local project list from Orca")
    return data["result"]["setups"]


def audit(rows, apply=False):
    keys = dict.fromkeys(row["repoId"] for row in rows if row.get("hostId") == "local"
                         and row.get("setupState") == "ready" and row.get("repoId"))
    records = {key: routing.saved(routing.location(key)) for key in keys}
    missing = [key for key in keys if not records[key]]
    if missing and apply:
        usage = routing.readings()
        routing.choose(usage)
        for key in missing:
            records[key] = routing.bind(key, usage)
    return {"local_projects": len(keys), "already_bound": len(keys) - len(missing),
            "unbound": sum(not entry for entry in records.values()),
            "assistants": {worker: sum(bool(entry) and entry["assistant"] == worker
                                       for entry in records.values()) for worker in routing.MODELS}}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--apply", action="store_true", help="Bind all unbound ready local projects")
    try:
        args = parser.parse_args()
        print(json.dumps(audit(projects(), args.apply), indent=2))
    except (OSError, ValueError, KeyError, TypeError, subprocess.SubprocessError) as exc:
        sys.exit(f"Orchestrator: {exc}")
