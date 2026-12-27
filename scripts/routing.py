"""Project-level assistant selection. No inference, credential export or project-file writes."""
import argparse
from datetime import datetime
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import time

MODELS = {"flash": "opencode-go/deepseek-v4.1-flash", "helium": "gemini-helium-high"}
HOME = Path.home()
LOCAL = Path(os.getenv("LOCALAPPDATA", HOME / ".local" / "share"))
STATE = LOCAL / "Codex" / "Orchestrator" / "projects"
if sys.platform == "darwin":
    APP_DATA = HOME / "Library" / "Application Support"
elif os.name == "nt":
    APP_DATA = Path(os.getenv("APPDATA", HOME))
else:
    APP_DATA = Path(os.getenv("XDG_CONFIG_HOME", HOME / ".config"))
ORCA = Path(os.getenv("ORCA_USER_DATA_PATH") or APP_DATA / "orca")
HIDDEN = getattr(subprocess, "CREATE_NO_WINDOW", 0)


def executable(worker):
    # GUI apps may have a different PATH from the shell that installed the skill.
    try:
        runtime = json.loads((HOME / ".orca/orchestrator/runtime.json").read_bytes())
        pinned = runtime.get(worker)
        if (pinned and Path(pinned).is_absolute() and Path(pinned).is_file()
                and Path(runtime["skill"]).resolve() == Path(__file__).resolve().parents[1]):
            return pinned
    except (OSError, ValueError, AttributeError, KeyError, TypeError):
        pass
    cmd = "opencode2" if worker == "flash" else "agy"
    name = cmd + (".exe" if os.name == "nt" else "")
    for folder in (HOME / ".local/bin", LOCAL / "agy/bin", HOME / ".agy/bin"):
        if (folder / name).is_file():
            return str(folder / name)
    found = shutil.which(cmd, path=os.getenv("PATH", ""))
    return found if found and Path(found).is_absolute() and Path(found).parent != Path.cwd() else None


def worker_env():
    return {k: v for k, v in os.environ.items()
            if not k.upper().startswith(("ORCA_", "CODEX_", "OPENAI_", "OPENCODE_CONFIG"))}


def common_repo(candidates, rows):
    """Accept an ambiguous workspace only if all candidates map to one local project."""
    if not candidates or any(not w.get("id") or w.get("hostId") != "local" for w in candidates):
        raise ValueError("Cannot verify local Orca workspace candidates")
    ids = {w["id"] for w in candidates}
    matches = [w for w in rows if w.get("id") in ids]
    repos = {w.get("repoId") for w in matches}
    if ({w["id"] for w in matches} != ids or any(w.get("hostId") != "local" for w in matches)
            or len(repos) != 1 or not all(repos)):
        raise ValueError("The matching workspaces do not identify one local Orca project")
    return repos.pop()


def project_key(root):
    """Orca project ids are shared by its worktrees. Never use the focused UI tab as the CLI root."""
    exe = os.getenv("ORCA_CLI_COMMAND") or shutil.which("orca-ide" if sys.platform.startswith("linux") else "orca")
    if exe:
        proc = subprocess.run([exe, "worktree", "show", "--worktree", "active", "--json"],
                              cwd=root, capture_output=True, timeout=12, creationflags=HIDDEN)
        data = json.loads(proc.stdout)
        if data.get("ok"):
            row = data["result"]["worktree"]
            repo = row.get("repoId") or row.get("projectId")
            if row.get("hostId") not in ("local", None) or not repo:
                raise ValueError("Expected a local Orca project")
            return repo
        error = data.get("error", {})
        if error.get("code") == "selector_ambiguous":
            # Several running chats can share the same folder. Resolve project ownership
            # by exact workspace ids without picking a chat or switching the focused tab.
            candidates = error.get("data", {}).get("workspaces", [])
            listing = subprocess.run([exe, "worktree", "list", "--limit", "500", "--json"],
                                     cwd=root, capture_output=True, timeout=12, creationflags=HIDDEN)
            result = json.loads(listing.stdout)
            if not result.get("ok"):
                raise ValueError("Cannot list matching Orca workspaces")
            return common_repo(candidates, result["result"]["worktrees"])
        if error.get("code") != "selector_not_found":
            raise ValueError("Cannot verify the current Orca project. Retry when Orca is ready.")
    elif os.getenv("ORCA_APP_VERSION"):
        raise ValueError("Orca CLI unavailable. Cannot verify the project.")
    # Standalone Codex sessions outside Orca: share a key across Git worktrees.
    if shutil.which("git"):
        git = subprocess.run(["git", "rev-parse", "--path-format=absolute", "--git-common-dir"],
                             cwd=root, capture_output=True, timeout=6, creationflags=HIDDEN)
        if not git.returncode:
            root = Path(git.stdout.decode().strip())
    return "path:" + os.path.normcase(str(root.resolve()))


def percentage(value):
    return type(value) in (int, float) and 0 <= value <= 100


def eligible(row):
    return (isinstance(row, dict) and "weekly" in row and row.get("installed", True)
            and all(percentage(row[k]) and row[k] < 100
                    for k in ("weekly", "session", "monthly") if k in row))


def choose(readings):
    # Dict order keeps the original assistant, Flash, on equal readings.
    pool = [k for k in MODELS if eligible(readings.get(k))]
    if not pool:
        raise ValueError("No usable weekly reading. Refresh usage in Orca and check sign-in.")
    return min(pool, key=lambda k: readings[k]["weekly"])


def orca_readings(series, now):
    """Orca v1 points = [change time (s), used %, reset time (s)]. Repeats are coalesced."""
    windows = {
        "flash": ("opencode-go", {"weekly": "weekly", "session": "session", "monthly": "monthly"}),
        "helium": ("antigravity", {"weekly": "gemini-weekly", "session": "gemini-5h"}),
    }
    out = {}
    for key, (provider, names) in windows.items():
        row = out[key] = {"source": "orca"}
        for kind, bucket in names.items():
            try:
                entries = series[f"local|{provider}|default|{bucket}"]
                at, used, reset = entries["points"][-1]
                if not percentage(used) or not 0 < at <= now + 60:
                    continue
                # Never compare the last value from a previous week with the new one.
                seconds = {"weekly": 604800, "session": 18000, "monthly": 2678400}[kind]
                if (reset is not None and reset <= now) or now - at > seconds:
                    continue
                if kind == "weekly":
                    row.update(at=at, reset=reset)
                row[kind] = used
            except (TypeError, ValueError, KeyError, IndexError):
                continue
    return out


def agy_readings(data, now):
    if data.get("status") != "SUCCESS":
        raise ValueError("Gemini quota unavailable")
    row = {"source": "agy", "at": now}
    for group in data["command"]["data"]["groups"]:
        for item in group["buckets"]:
            key = {"gemini-weekly": "weekly", "gemini-5h": "session"}.get(item["id"])
            if not key:
                continue
            left = item.get("remaining_fraction")
            if type(left) not in (float, int) or not 0 <= left <= 1:
                raise ValueError("Invalid Gemini quota")
            reset = item.get("reset_time")
            reset = int(datetime.fromisoformat(reset).timestamp()) if reset else None
            if reset and reset <= now:
                continue
            if key == "weekly":
                row["reset"] = reset
            row[key] = round(100 * (1 - left), 6)
    if "weekly" not in row:
        raise ValueError("Missing Gemini weekly quota")
    return row


def readings(live=True):
    try:
        cache = json.loads((ORCA / "orca-usage-readings.json").read_bytes())
        series = cache.get("series", {}) if isinstance(cache, dict) and cache.get("version") == 1 else {}
    except (OSError, ValueError):
        series = {}
    out = orca_readings(series, int(time.time()))
    if live and (agy := executable("helium")):
        try:
            proc = subprocess.run([agy, "usage", "--json"], stdin=subprocess.DEVNULL,
                                  capture_output=True, timeout=15, env=worker_env(),
                                  cwd=Path(__file__).parent, creationflags=HIDDEN, check=True)
            out["helium"] = agy_readings(json.loads(proc.stdout), int(time.time()))
        except (OSError, ValueError, TypeError, KeyError, AttributeError, subprocess.SubprocessError):
            pass  # Keep the current Orca reading, marked with its original source.
    for key, row in out.items():
        row["installed"] = bool(executable(key))
        row["eligible"] = eligible(row)
    return out


def saved(path):
    try:
        record = json.loads(path.read_bytes())
    except FileNotFoundError:
        return None
    if (not isinstance(record, dict) or record.get("version") != 1
            or record.get("assistant") not in MODELS
            or record.get("model") != MODELS[record["assistant"]]
            or not isinstance(record.get("usage"), dict)
            or not isinstance(record.get("created"), int)):
        raise ValueError("Unrecognized project binding. Refusing to switch assistants.")
    return record


def location(key):
    # workspace.list uses the raw repoId. worktree show also exposes "repo:<id>".
    if not key.startswith(("repo:", "path:")):
        key = "repo:" + key
    return STATE / (hashlib.sha256(key.encode("utf-8")).hexdigest() + ".json")


def bind(key, usage=None):
    path = location(key)
    if record := saved(path):
        return record
    usage = readings() if usage is None else usage
    try:
        assistant = choose(usage)
    except ValueError:
        if record := saved(path):
            return record
        raise
    record = {"version": 1, "assistant": assistant, "model": MODELS[assistant],
              "created": int(time.time()), "usage": usage}
    path.parent.mkdir(parents=True, exist_ok=True)
    # Publish the complete file once. Even simultaneous first launches cannot overwrite it.
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as temp:
        tmp = Path(temp.name)
        temp.write(json.dumps(record, allow_nan=False).encode())
    try:
        if os.name == "nt":
            os.rename(tmp, path)
        else:
            os.link(tmp, path)
    except FileExistsError:
        return saved(path)
    finally:
        tmp.unlink(missing_ok=True)
    return record


def status(key, live=True):
    record = saved(location(key))
    current = readings(live)
    if record:
        row = record["usage"].get("helium", {})
        # Use a newer CLI sample until the Orca history catches up.
        if (row.get("source") == "agy" and row.get("at", 0) > current["helium"].get("at", 0)
                and time.time() - row["at"] < 3600 and (row.get("reset") or float("inf")) > time.time()):
            current["helium"] = {**row, "source": "snapshot"}
    return {"coordinator": "Codex", "binding": record, "usage": current}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=["start", "status", "refresh"])
    parser.add_argument("--project-id", help="Local workspace.list projectId, supplied by Orca's worker")
    args = parser.parse_args()
    key = args.project_id or project_key(Path.cwd())
    if args.action == "start":
        bind(key)
    print(json.dumps(status(key, live=args.action == "refresh"), allow_nan=False))


if __name__ == "__main__":
    try:
        main()
    except (ValueError, OSError, KeyError, TypeError, subprocess.SubprocessError) as exc:
        sys.exit(f"Orchestrator: {exc}")
