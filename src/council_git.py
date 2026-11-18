"""Prepare and apply reviewed edits to a separate local Git checkout."""
import difflib
import os
from pathlib import Path, PurePosixPath
import re
import subprocess
import tempfile

MAX_FILES = 4
MAX_FILE_BYTES = 12_000
MAX_DIFF = 24_000
PATH_PART = re.compile(r"[A-Za-z0-9_][A-Za-z0-9_.-]*\Z")
RESERVED = re.compile(r"(?:CON|PRN|AUX|NUL|COM[0-9]|LPT[0-9])(?:\.|$)", re.I)


class FixError(ValueError):
    pass


def git(root, *args):
    env = {k: v for k, v in os.environ.items() if not k.upper().startswith("GIT_")}
    env.update(GIT_CONFIG_NOSYSTEM="1", GIT_CONFIG_GLOBAL=os.devnull,
               GIT_TERMINAL_PROMPT="0", GIT_NO_REPLACE_OBJECTS="1")
    result = subprocess.run(
        ["git", "-c", "core.hooksPath=" + os.devnull, "-c", "core.fsmonitor=false",
         "-c", "core.autocrlf=false", "-c", "protocol.allow=never",
         "-c", "protocol.file.allow=always", "-c", "submodule.recurse=false",
         "-C", str(root), *args],
        capture_output=True, env=env, timeout=60,
    )
    if result.returncode:
        raise FixError(f"Git {args[0]} failed (exit {result.returncode}).")
    return result.stdout


def repo_slug(url):
    match = re.fullmatch(
        r"(?:https://github\.com/|git@github\.com:|ssh://git@github\.com/)"
        r"([A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+?)(?:\.git)?", url.strip(), re.I)
    return match[1].lower() if match else None


def source(config, repo):
    entry = config.get("projects", {}).get(repo)
    if not isinstance(entry, dict) or not isinstance(entry.get("checkout"), str):
        raise FixError("This repository has no operator-configured local checkout.")
    checkout = Path(entry["checkout"])
    if not checkout.is_absolute():
        raise FixError("The configured checkout must be an absolute path.")
    checkout = checkout.resolve()
    if Path(git(checkout, "rev-parse", "--show-toplevel").decode().strip()).resolve() != checkout:
        raise FixError("The configured checkout must be the repository root.")
    if repo_slug(git(checkout, "remote", "get-url", "origin").decode()) != repo.lower():
        raise FixError("The configured checkout does not match the tracked repository.")
    base = git(checkout, "rev-parse", "--verify", "HEAD^{commit}").decode().strip()
    return checkout, base, entry.get("paths", [])


def safe_path(value):
    return (isinstance(value, str) and len(value) <= 200
            and all(PATH_PART.fullmatch(part) and not part.endswith(".")
                    and not RESERVED.match(part) for part in value.split("/")))


def files_at(checkout, base, paths, allowlist):
    if (not isinstance(paths, list) or not 1 <= len(paths) <= MAX_FILES
            or not isinstance(allowlist, list)
            or any(not safe_path(p) or p not in allowlist for p in paths)
            or len({p.casefold() for p in paths}) != len(paths)):
        raise FixError("Select up to four distinct, configured repository paths.")
    files = {}
    for path in paths:
        entry = git(checkout, "ls-tree", "-z", base, "--", path)
        if not entry.startswith((b"100644 blob ", b"100755 blob ")) or not entry.endswith(
                b"\t" + path.encode() + b"\0"):
            raise FixError("Each path must be a tracked regular file.")
        object_name = base + ":" + path
        if int(git(checkout, "cat-file", "-s", object_name)) > MAX_FILE_BYTES:
            raise FixError("A selected file exceeds 12 KB.")
        try:
            value = git(checkout, "show", object_name).decode("utf-8")
        except UnicodeDecodeError as exc:
            raise FixError("Only UTF-8 text files are supported.") from exc
        if "\0" in value:
            raise FixError("Only UTF-8 text files are supported.")
        files[path] = value
    return files


def preview(files, edits):
    if not isinstance(edits, list) or not 1 <= len(edits) <= 12:
        raise FixError("A proposal must contain one to twelve text edits.")
    updated = files.copy()
    for edit in edits:
        if not isinstance(edit, dict):
            raise FixError("Invalid text edit.")
        path, old, new = (edit.get(k) for k in ("path", "old", "new"))
        if (not isinstance(path, str) or path not in updated
                or not isinstance(old, str) or not old
                or not isinstance(new, str) or "\0" in new
                or len(new) > MAX_FILE_BYTES or updated[path].count(old) != 1):
            raise FixError("Every edit must replace one exact, unique text match.")
        updated[path] = updated[path].replace(old, new, 1)
    changed = {p: value for p, value in updated.items() if value != files[p]}
    diff = "".join(
        line if line.endswith("\n") else line + "\n\\ No newline at end of file\n"
        for path, value in changed.items()
        for line in difflib.unified_diff(files[path].splitlines(keepends=True),
                                         value.splitlines(keepends=True),
                                         "a/" + path, "b/" + path)
    )
    if not diff or len(diff) > MAX_DIFF:
        raise FixError("The proposal has no change or exceeds the review limit.")
    return changed, diff


def apply(config, run, candidate, root, still_current):
    checkout, base, allowed = source(config, run["repo"])
    if base != candidate["base"]:
        raise FixError("The checkout HEAD changed. Draft a new proposal.")
    originals = files_at(checkout, base, candidate["paths"], allowed)
    modified, diff = preview(originals, candidate["edits"])
    if diff != candidate["diff"]:
        raise FixError("The preview changed. Draft a new proposal.")
    root.mkdir(exist_ok=True)
    target = Path(tempfile.mkdtemp(prefix=f"run-{run['id']}-", dir=root))
    branch = "council/" + target.name
    git(target, "init")
    git(target, "fetch", "--no-tags", "--no-recurse-submodules", str(checkout), base)
    git(target, "checkout", "-b", branch, base)
    for path, value in modified.items():
        file = target.joinpath(*PurePosixPath(path).parts)
        # Git attributes and checkout conversion must not change the approved input.
        if not file.resolve().is_relative_to(target) or file.read_bytes() != originals[path].encode():
            raise FixError("Checkout bytes differ from the approved Git blob.")
        file.write_bytes(value.encode("utf-8"))
    git(target, "add", "--", *modified)
    actual = git(target, "diff", "--cached", "--name-only", "-z").decode().split("\0")
    if set(actual[:-1]) != modified.keys():
        raise FixError("The staged files differ from the reviewed change.")
    for path, value in modified.items():
        if git(target, "show", ":" + path) != value.encode("utf-8"):
            raise FixError("Staged bytes differ from the approved edit.")
    git(target, "diff", "--cached", "--check")
    if not still_current():
        raise FixError("The project blocker changed before the candidate was committed.")
    git(target, "-c", "user.name=Mission Control Council", "-c",
        "user.email=council@localhost", "-c", "commit.gpgsign=false", "commit",
        "-m", f"Council candidate for run {run['id']}")
    return {"branch": branch, "checkout": str(target), "base": base,
            "commit": git(target, "rev-parse", "HEAD").decode().strip(),
            "verification": "Exact staged bytes and git diff --check passed"}
