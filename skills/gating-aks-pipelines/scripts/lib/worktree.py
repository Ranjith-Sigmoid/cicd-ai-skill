"""Fingerprint of a git working tree: HEAD + uncommitted diff + untracked files.

Used so a validation report is invalidated by ANY change, committed or not.
Files ignored by .gitignore and the skill's own .aks-cicd/ directory are not included.
"""
import hashlib
import os
import subprocess
import sys


def fingerprint(repo):
    def git(*a):
        return subprocess.run(["git", "-C", repo, *a], capture_output=True).stdout
    h = hashlib.sha256()
    h.update(git("rev-parse", "HEAD"))
    h.update(git("diff", "HEAD", "--binary"))
    for path in sorted(git("ls-files", "--others", "--exclude-standard", "-z").split(b"\0")):
        if not path or path.startswith(b".aks-cicd/"):
            continue
        h.update(path)
        try:
            with open(os.path.join(repo, path.decode()), "rb") as fh:
                h.update(fh.read())
        except OSError:
            pass
    return h.hexdigest()


if __name__ == "__main__":
    print(fingerprint(sys.argv[1] if len(sys.argv) > 1 else "."))
