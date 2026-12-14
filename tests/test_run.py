import ast
import sys

import pytest
from conftest import SCRIPTS

import run


@pytest.fixture
def builds(monkeypatch):
    done = []

    def build(folder, requirements):
        done.append(folder)
        python = run.python_in(folder)
        python.parent.mkdir(parents=True, exist_ok=True)
        python.write_text("")
    monkeypatch.setattr(run, "build", build)
    return done


def test_environment_is_rebuilt_only_when_requirements_change(tmp_path, builds):
    req = tmp_path / "requirements.txt"
    req.write_text("a==1")
    data = tmp_path / "data"
    counts = []
    for text in ("a==1", "a==1", "a==2"):
        req.write_text(text)
        assert run.ensure_env(data, req) == run.python_in(data / "venv")
        counts.append(len(builds))
    assert counts == [1, 1, 2]


def test_interrupted_setup_is_repeated(tmp_path, monkeypatch, builds):
    req = tmp_path / "requirements.txt"
    req.write_text("a==1")
    good = run.build

    def broken(folder, requirements):
        good(folder, requirements)
        raise KeyboardInterrupt
    monkeypatch.setattr(run, "build", broken)
    with pytest.raises(KeyboardInterrupt):
        run.ensure_env(tmp_path / "data", req)
    monkeypatch.setattr(run, "build", good)
    run.ensure_env(tmp_path / "data", req)
    assert len(builds) == 2


def test_unfilled_data_folder_is_refused(capsys):
    assert run.main(["--data", "${CLAUDE_PLUGIN_DATA}", "check"]) == 2
    assert "Traceback" not in capsys.readouterr().out


def test_old_python_gets_a_plain_message(monkeypatch, capsys):
    monkeypatch.setattr(sys, "version_info", (3, 9, 1))
    assert run.main(["--data", "x", "check"]) == 2
    assert "Monet needs Python 3.11 or newer. This is 3.9." in capsys.readouterr().out


def test_run_can_be_read_by_old_python():
    ast.parse((SCRIPTS / "run.py").read_text("utf-8"), feature_version=(3, 7))


def test_lock_of_a_killed_setup_does_not_block(tmp_path, builds, monkeypatch):
    req = tmp_path / "requirements.txt"
    req.write_text("a==1")
    data = tmp_path / "data"
    data.mkdir()
    (data / ".setup-lock").write_text("")
    monkeypatch.setattr(run, "WAIT", 0)
    assert run.ensure_env(data, req) and len(builds) == 1


def test_second_run_waits_for_the_first(tmp_path, builds, monkeypatch):
    import subprocess
    data = tmp_path / "data"
    data.mkdir()
    code = ("import sys, time; from pathlib import Path; sys.path.insert(0, sys.argv[1]); import run\n"
            "with open(sys.argv[2], 'a+') as f: assert run.take(f); print('mine', flush=True); time.sleep(30)")
    other = subprocess.Popen([sys.executable, "-c", code, str(SCRIPTS), str(data / ".setup-lock")], stdout=subprocess.PIPE, text=True)
    try:
        assert other.stdout.readline().strip() == "mine"
        req = tmp_path / "requirements.txt"
        req.write_text("a==1")
        monkeypatch.setattr(run, "WAIT", 0)
        with pytest.raises(RuntimeError, match="Another run"):
            run.ensure_env(data, req)
        other.kill()
        other.wait()
        assert run.ensure_env(data, req)        # the system frees the lock of a killed run
    finally:
        other.kill()


def test_failed_installation_names_both_causes(tmp_path, monkeypatch, capsys):
    import subprocess

    def build(*a):
        raise subprocess.CalledProcessError(1, "pip")
    monkeypatch.setattr(run, "build", build)
    assert run.main(["--data", str(tmp_path), "check"]) == 2
    out = capsys.readouterr().out
    assert "internet" in out and "newer than monet" in out


def test_requirements_cover_old_and_new_python():
    lines = [l for l in (SCRIPTS / "requirements.txt").read_text().splitlines() if l.startswith("numpy")]
    assert [l.split(";")[1].strip() for l in lines] == ['python_version < "3.15"', 'python_version >= "3.15"']
