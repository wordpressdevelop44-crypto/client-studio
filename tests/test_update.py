"""Tests for the update mechanism (maintenance.update_status / install_update) on throw-away git repositories.

    python tests/test_update.py
"""
import shutil, subprocess, sys, tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import maintenance

OK, FAIL = [], []


def check(name, cond, info=""):
    (OK if cond else FAIL).append(name)
    print(("PASS " if cond else "FAIL ") + name + ("" if cond else f"   -> {str(info)[:300]}"))


def git(cwd, *args):
    subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@example.invalid", "-c", "init.defaultBranch=main", *args],
                   cwd=cwd, check=True, capture_output=True)


def commit(repo, name, text, msg):
    (repo / name).parent.mkdir(parents=True, exist_ok=True)
    (repo / name).write_text(text, encoding="utf-8")
    git(repo, "add", "-A")
    git(repo, "commit", "-q", "-m", msg)


def main():
    root = Path(tempfile.mkdtemp(prefix="cs-update-"))
    try:
        dev, origin, user = root / "dev", root / "origin.git", root / "user"
        dev.mkdir()
        git(dev, "init", "-q")
        commit(dev, "server.py", "v1\n", "first")
        commit(dev, "engine/package-lock.json", "{}\n", "lock")
        git(root, "clone", "-q", "--bare", str(dev), str(origin))
        git(root, "clone", "-q", str(origin), str(user))
        engine = user / "engine"

        st = maintenance.update_status(user, fetch=True)
        check("fresh copy: git, on main, nothing to update", st["git"] and st["branch"] == "main" and st["behind"] == 0, st)

        git(dev, "remote", "add", "origin", str(origin))
        commit(dev, "server.py", "v2\n", "Better captions")
        commit(dev, "engine/package-lock.json", '{"v": 2}\n', "New Remotion")
        git(dev, "push", "-q", "origin", "main")
        st = maintenance.update_status(user, fetch=True)
        check("update found with its changes", st["behind"] == 2 and st["changes"] == ["New Remotion", "Better captions"], st)

        (user / "server.py").write_text("changed by hand\n", encoding="utf-8")
        try:
            maintenance.install_update(user, engine)
            check("hand-changed code blocks the update", False)
        except ValueError as e:
            check("hand-changed code blocks the update", "by hand" in str(e), e)
        check("blocked update changed nothing", (user / "server.py").read_text(encoding="utf-8") == "changed by hand\n")
        git(user, "checkout", "--", "server.py")

        (user / "notes.txt").write_text("untracked file is fine\n", encoding="utf-8")
        res = maintenance.install_update(user, engine)
        check("update installed", (user / "server.py").read_text(encoding="utf-8") == "v2\n" and res["commit"], res)
        check("update reports new engine packages", res["packagesChanged"] is True and res["pythonChanged"] is False, res)
        check("untracked file kept", (user / "notes.txt").exists())
        try:
            maintenance.install_update(user, engine)
            check("second update says up to date", False)
        except ValueError as e:
            check("second update says up to date", "up to date" in str(e), e)

        plain = root / "plain"
        plain.mkdir()
        check("copy without git explains what to do", maintenance.update_status(plain)["git"] is False)
    finally:
        shutil.rmtree(root, ignore_errors=True)
    print(f"\n{len(OK)} passed, {len(FAIL)} failed")
    return 1 if FAIL else 0


if __name__ == "__main__":
    sys.exit(main())
