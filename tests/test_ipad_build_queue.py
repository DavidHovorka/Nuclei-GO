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
