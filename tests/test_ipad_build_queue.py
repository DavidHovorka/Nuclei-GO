"""Exercise queue scripts without GitHub writes, Xcode or device access."""

import json
import os
import shutil
import subprocess

import pytest
from conftest import REPO_ROOT

SHA = "a" * 40
OTHER_SHA = "b" * 40


def executable(path, source):
    path.write_text(source)
    path.chmod(0o755)


@pytest.fixture
def watcher(tmp_path):
    (tmp_path / "scripts").mkdir()
    shutil.copy(REPO_ROOT / "scripts/ipad_build_watch.sh", tmp_path / "scripts")
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    executable(
        bin_dir / "git",
        '#!/bin/bash\ncase "$1" in\n'
        'rev-parse) pwd ;;\nfetch) exit "${FETCH_STATUS:-0}" ;;\n'
        'merge-base) exit "${ANCESTOR_STATUS:-0}" ;;\nesac\n',
    )
    executable(
        bin_dir / "gh",
        '#!/bin/bash\nprintf "%s\\n" "$*" >> github-calls\n'
        'case "$2" in\nlist) printf "%s\\n" "$REQUEST" ;;\n'
        'close) exit "${CLOSE_STATUS:-0}" ;;\n'
        'comment) exit "${COMMENT_STATUS:-0}" ;;\nesac\n',
    )
    executable(
        tmp_path / "scripts/ipad_install.sh",
        '#!/bin/bash\necho install >> installs\necho "SECRET device /private/local/path"\n'
        'exit "${INSTALL_STATUS:-0}"\n',
    )
    env = {**os.environ, "PATH": f"{bin_dir}:{os.environ['PATH']}", "REQUEST": f"42 {SHA}"}
    env.pop("IPAD_BUILD_WATCH_LOCKED", None)

    def run(**overrides):
        return subprocess.run(
            ["bash", "scripts/ipad_build_watch.sh", "--once"],
            cwd=tmp_path,
            env={**env, **overrides},
            text=True,
            capture_output=True,
            timeout=10,
        )

    return tmp_path, run


def test_fetch_failure_does_not_install(watcher):
    root, run = watcher
    assert run(FETCH_STATUS="1").returncode == 1
    assert not (root / "installs").exists()
    assert "close" not in (root / "github-calls").read_text()


def test_reporting_outage_does_not_repeat_successful_install(watcher):
    root, run = watcher
    assert run(CLOSE_STATUS="1").returncode == 1
    assert run().returncode == 0
    assert (root / "installs").read_text().splitlines() == ["install"]


def test_failed_install_posts_only_safe_metadata_and_can_retry(watcher):
    root, run = watcher
    assert run(INSTALL_STATUS="7").returncode == 0
    calls = (root / "github-calls").read_text()
    assert "exit 7" in calls and "--add-label ipad-build-failed" in calls
    assert not any(secret in calls for secret in ["SECRET", "/private", ".cache", ".log"])
    assert "close" not in calls
    assert run().returncode == 0
    assert len((root / "installs").read_text().splitlines()) == 2


def test_commit_outside_main_is_not_built(watcher):
    root, run = watcher
    assert run(ANCESTOR_STATUS="1").returncode == 0
    assert not (root / "installs").exists()
    assert "exit 125" in (root / "github-calls").read_text()


def test_lock_recovers_after_owner_is_killed(watcher):
    root, run = watcher
    lock = root / ".cache/ipad-build-watch.lock"
    lock.parent.mkdir()
    owner = subprocess.Popen(
        [
            "python3",
            "-c",
            "import fcntl,sys,time; f=open(sys.argv[1],'a'); "
            "fcntl.flock(f,fcntl.LOCK_EX); print('locked',flush=True); time.sleep(30)",
            str(lock),
        ],
        stdout=subprocess.PIPE,
        text=True,
    )
    try:
        assert owner.stdout.readline() == "locked\n"
        assert run().returncode != 0
    finally:
        owner.kill()
        owner.wait()
        owner.stdout.close()
    assert run().returncode == 0


def test_watcher_filter_skips_failed_and_malformed_requests():
    if not shutil.which("jq"):
        pytest.skip("jq is unavailable")
    script = (REPO_ROOT / "scripts/ipad_build_watch.sh").read_text()
    query = script.split("--jq '", 1)[1].split("'", 1)[0]
    issues = [
        {"number": 1, "body": f"<!-- ipad-build sha={SHA} -->", "labels": []},
        {"number": 2, "body": "not a request", "labels": []},
        {
            "number": 3,
            "body": f"<!-- ipad-build sha={OTHER_SHA} -->",
            "labels": [{"name": "ipad-build-failed"}],
        },
    ]
    result = subprocess.run(["jq", "-r", query], input=json.dumps(issues), text=True, capture_output=True)
    assert result.returncode == 0, result.stderr
    assert result.stdout.strip() == f"1 {SHA}"
    result = subprocess.run(["jq", "-r", query], input="[]", text=True, capture_output=True)
    assert result.returncode == 0 and result.stdout == ""


@pytest.fixture
def queue(tmp_path):
    import yaml

    workflow = yaml.safe_load((REPO_ROOT / ".github/workflows/ipad-build-queue.yml").read_text())
    script = workflow["jobs"]["queue"]["steps"][0]["run"]
    (tmp_path / "queue.sh").write_text(script)
    executable(
        tmp_path / "gh",
        """#!/usr/bin/env python3
import json
import os
import subprocess
import sys
from pathlib import Path
args = sys.argv[1:]
with open("calls.jsonl", "a") as out:
    out.write(json.dumps(args) + "\\n")
state = json.loads(Path("state.json").read_text())
if args[:2] == ["label", "create"]:
    sys.exit(0)
if args[:2] == ["issue", "list"]:
    data = state.get("latest", [])
elif args[:2] == ["issue", "create"]:
    print("https://github.com/test/repo/issues/50")
    sys.exit(0)
elif args[:2] == ["issue", "close"]:
    sys.exit(0)
elif args[0] == "api":
    endpoint = next(a for a in args[1:] if a.startswith("repos/"))
    if "/compare/" in endpoint:
        if state.get("compare_failure"):
            sys.exit(1)
        data = state["comparison"]
    elif "/actions/" in endpoint:
        data = {"workflow_runs": [{"head_sha": os.environ["CANDIDATE_SHA"]}]}
    elif "/issues?" in endpoint:
        if state.get("list_failure"):
            sys.exit(1)
        data = state.get("open", [])
    elif endpoint.endswith("/commits/main"):
        data = {"sha": os.environ["CANDIDATE_SHA"]}
    else:
        data = {"parents": [{"sha": "c" * 40}]}
else:
    raise AssertionError(args)
if "--jq" in args:
    result = subprocess.run(["jq", "-r", args[args.index("--jq") + 1]],
                            input=json.dumps(data), text=True)
    sys.exit(result.returncode)
print(json.dumps(data))
""",
    )

    def run(state, force=False):
        (tmp_path / "state.json").write_text(json.dumps(state))
        env = {
            **os.environ,
            "PATH": f"{tmp_path}:{os.environ['PATH']}",
            "GH_REPO": "test/repo",
            "FORCE": "true" if force else "false",
            "ASSIGNEE": "collaborator",
            "CANDIDATE_SHA": SHA,
        }
        result = subprocess.run(["bash", "queue.sh"], cwd=tmp_path, env=env, text=True, capture_output=True)
        calls = [json.loads(line) for line in (tmp_path / "calls.jsonl").read_text().splitlines()]
        return result, calls

    return run


def queued_commit(sha=OTHER_SHA, state=None):
    request = {"number": 40, "body": f"<!-- ipad-build sha={sha} -->"}
    if state:
        request["state"] = state
    return [request]


@pytest.mark.parametrize(
    ("relation", "files", "expected"),
    [
        ("behind", [{"filename": "app/a"}], False),
        ("ahead", [{"filename": "docs/a"}], False),
        ("ahead", [{"filename": "docs/a", "previous_filename": "app/a"}], True),
        ("ahead", [{"filename": f"docs/{n}"} for n in range(300)], True),
    ],
)
def test_queue_orders_commits_and_handles_compare_limits(queue, relation, files, expected):
    result, calls = queue({"latest": queued_commit(), "comparison": {"status": relation, "files": files}})
    assert result.returncode == 0, result.stderr
    assert any(call[:2] == ["issue", "create"] for call in calls) == expected


def test_first_non_app_commit_is_not_queued(queue):
    result, calls = queue({"comparison": {"status": "ahead", "files": [{"filename": "docs/a"}]}})
    assert result.returncode == 0, result.stderr
    assert not any(call[:2] == ["issue", "create"] for call in calls)


def test_dispatch_resolves_main_and_keeps_assignment(queue):
    result, calls = queue({}, force=True)
    assert result.returncode == 0, result.stderr
    assert any("repos/test/repo/commits/main" in call for call in calls)
    create = next(call for call in calls if call[:2] == ["issue", "create"])
    assert create[create.index("--assignee") + 1] == "collaborator"
    assert f"<!-- ipad-build sha={SHA} -->" in create[create.index("--body") + 1]


def test_duplicate_request_retries_superseding_without_closing_newer_issues(queue):
    result, calls = queue({"latest": queued_commit(SHA), "open": [{"number": n} for n in [39, 40, 41, 45]]})
    assert result.returncode == 0, result.stderr
    assert not any(call[:2] == ["issue", "create"] for call in calls)
    closed = [call[2] for call in calls if call[:2] == ["issue", "close"]]
    assert closed == ["39"]
    assert any("--paginate" in call for call in calls)


def test_superseding_api_failure_fails_the_workflow(queue):
    result, calls = queue({"latest": queued_commit(SHA), "list_failure": True})
    assert result.returncode != 0
    assert not any(call[:2] == ["issue", "close"] for call in calls)


@pytest.mark.parametrize(("state", "expected"), [("OPEN", True), ("open", True), ("CLOSED", False)])
def test_open_request_for_older_commit_is_replaced_without_app_changes(queue, state, expected):
    comparison = {"status": "ahead", "files": [{"filename": "results/a"}]}
    result, calls = queue({"latest": queued_commit(state=state), "comparison": comparison, "open": [{"number": 40}]})
    assert result.returncode == 0, result.stderr
    assert any(call[:2] == ["issue", "create"] for call in calls) == expected
    closed = [call[2] for call in calls if call[:2] == ["issue", "close"]]
    assert closed == (["40"] if expected else [])


def test_open_request_for_newer_commit_is_kept(queue):
    comparison = {"status": "behind", "files": [{"filename": "results/a"}]}
    result, calls = queue({"latest": queued_commit(state="OPEN"), "comparison": comparison})
    assert result.returncode == 0, result.stderr
    assert not any(call[:2] in (["issue", "create"], ["issue", "close"]) for call in calls)


def test_workflow_script_is_valid_bash(tmp_path):
    import yaml

    workflow = yaml.safe_load((REPO_ROOT / ".github/workflows/ipad-build-queue.yml").read_text())
    script = tmp_path / "queue.sh"
    script.write_text(workflow["jobs"]["queue"]["steps"][0]["run"])
    result = subprocess.run(["bash", "-n", str(script)], text=True, capture_output=True)
    assert result.returncode == 0, result.stderr
