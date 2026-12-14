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
