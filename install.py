"""Install only the Codex skill and the per-user path configuration. No network access."""
import argparse
import json
import os
from pathlib import Path
import shutil
import sys
import tempfile
import uuid

ROOT = Path(__file__).resolve().parent
FILES = ("SKILL.md", "agents/openai.yaml", "scripts/flash.py", "scripts/helium.py",
         "scripts/routing.py", "scripts/projects.py")


def binary(*names):
    # Do not search the current checkout for launchers.
    paths = [p for p in os.get_exec_path() if os.path.isabs(p) and Path(p).resolve() != Path.cwd()]
    for name in names:
        found = shutil.which(name, path=os.pathsep.join(paths))
        if found and Path(found).is_absolute() and Path(found).resolve().parent != Path.cwd():
            return str(Path(found).absolute())
    return None


def install(home, codex, upgrade=False):
    skill = codex / "skills" / "orchestrator"
    conf = home / ".orca" / "orchestrator" / "runtime.json"
    if skill.is_symlink() or (hasattr(skill, "is_junction") and skill.is_junction()):
        raise ValueError("Choose a regular skill folder. Links are not replaced.")
    if skill.resolve() == ROOT or ROOT.is_relative_to(skill.resolve()):
        raise ValueError("Run the installer from a separate checkout or extracted release.")
    for filename in FILES:
        source = ROOT / filename
        if source.is_symlink() or not source.resolve().is_relative_to(ROOT) or not source.is_file():
            raise ValueError("Missing or linked source: " + filename)
    same = skill.is_dir() and all(
        (skill / f).is_file() and (skill / f).read_bytes() == (ROOT / f).read_bytes()
        for f in FILES)
    if skill.exists() and not same and not upgrade:
        raise ValueError("Existing skill differs. Inspect it first. --upgrade preserves a backup.")
    if conf.exists():
        previous = json.loads(conf.read_text(encoding="utf-8"))
        if previous.get("skill") != str(skill) and not upgrade:
            raise ValueError("Runtime already points to another skill. Check CODEX_HOME.")
    config = {"python": sys.executable, "skill": str(skill),
              "flash": binary("opencode2"), "helium": binary("agy")}
    skill.parent.mkdir(parents=True, exist_ok=True)
    conf.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    suffix = uuid.uuid4().hex[:12]
    backup = None
    temp = conf.with_name("runtime-" + suffix + ".tmp")
    try:
        temp.write_text(json.dumps(config, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        if not same:
            with tempfile.TemporaryDirectory(dir=skill.parent) as tmp:
                stage = Path(tmp) / "orchestrator"
                for f in FILES:
                    (stage / f).parent.mkdir(parents=True, exist_ok=True)
                    shutil.copyfile(ROOT / f, stage / f)
                if skill.exists():
                    backup = codex / "orchestrator-backups" / suffix
                    backup.parent.mkdir(exist_ok=True)
                    skill.rename(backup)
                try:
                    stage.rename(skill)
                    os.replace(temp, conf)
                except OSError:
                    if skill.exists() and not stage.exists():
                        skill.rename(stage)
                    if backup:
                        backup.rename(skill)
                    raise
        else:
            os.replace(temp, conf)
    finally:
        temp.unlink(missing_ok=True)
    return {"skill": str(skill), "runtime": str(conf), "unchanged": same,
            "backup": str(backup) if backup else None}


if __name__ == "__main__":
    if sys.version_info < (3, 11):
        sys.exit("Python 3.11+ required")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--upgrade", action="store_true", help="Back up an existing skill and replace it")
    args = parser.parse_args()
    try:
        home = Path.home()
        codex = Path(os.getenv("CODEX_HOME") or home / ".codex").expanduser()
        if not codex.is_absolute():
            raise ValueError("CODEX_HOME must be absolute")
        print(json.dumps(install(home, codex, args.upgrade), indent=2))
    except (OSError, ValueError) as exc:
        sys.exit(f"Install failed: {exc}")
