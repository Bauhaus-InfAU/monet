import json

import pytest

from monetlib.cli import main
from monetlib.key import find_key


def write(path, text):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, "utf-8")
    return path


def test_order_environment_project_home(tmp_path, monkeypatch):
    project = tmp_path / "project"
    write(tmp_path / "home" / ".monet" / ".env", "GEMINI_API_KEY=from-home\n")
    env = write(project / ".env", "GEMINI_API_KEY=from-project\n")
    monkeypatch.setenv("GEMINI_API_KEY", "from-environment")
    assert find_key(project / "monet")[0] == "from-environment"
    monkeypatch.delenv("GEMINI_API_KEY")
    assert find_key(project / "monet")[0] == "from-project"
    env.unlink()
    assert find_key(project / "monet")[0] == "from-home"
    (tmp_path / "home" / ".monet" / ".env").unlink()
    assert find_key(project / "monet") is None


def test_gemini_name_wins_over_google(tmp_path, monkeypatch):
    monkeypatch.setenv("GOOGLE_API_KEY", "google")
    assert find_key(tmp_path)[0] == "google"
    monkeypatch.setenv("GEMINI_API_KEY", "gemini")
    assert find_key(tmp_path)[0] == "gemini"


def test_project_env_is_found_from_subfolder(tmp_path):
    write(tmp_path / "project" / ".env", "OTHER=1\nGOOGLE_API_KEY=word\n")
    key, where = find_key(tmp_path / "project" / "04_Image" / "monet")
    assert key == "word" and str(tmp_path / "project" / ".env") in where and "word" not in where


def test_env_file_without_key_is_passed_over(tmp_path):
    write(tmp_path / "project" / "sub" / ".env", "OTHER=1\n")
    write(tmp_path / "project" / ".env", "GEMINI_API_KEY=word\n")
    assert find_key(tmp_path / "project" / "sub" / "monet")[0] == "word"


def test_check_never_prints_the_key(tmp_path, capsys, monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "secret-word")
    assert main(["check", "--monet", str(tmp_path)]) == 0
    out = capsys.readouterr().out
    assert "secret-word" not in out
    answer = json.loads(out.splitlines()[-1])
    assert answer["key"] == "found in environment variable GEMINI_API_KEY" and answer["project"] is False


def test_check_without_key(tmp_path, capsys):
    assert main(["check", "--monet", str(tmp_path)]) == 0
    assert json.loads(capsys.readouterr().out.splitlines()[-1])["key"] == "missing"


@pytest.mark.parametrize("encoding", ["utf-16", "utf-8-sig", "cp1252"])
def test_env_file_from_windows_editors(tmp_path, encoding):
    (tmp_path / ".env").write_bytes("# für Büro\nGEMINI_API_KEY=word\n".encode(encoding))
    assert find_key(tmp_path)[0] == "word"


def test_env_file_with_hidden_ending_is_named(tmp_path, capsys):
    """Notepad saves .env as .env.txt, and Windows hides the ending."""
    write(tmp_path / "project" / ".env.txt", "GEMINI_API_KEY=secret-word\n")
    assert main(["check", "--monet", str(tmp_path / "project" / "monet")]) == 0
    out = capsys.readouterr().out
    answer = json.loads(out.splitlines()[-1])
    assert answer["key"] == "missing" and ".env.txt" in answer["hint"] and "secret-word" not in out


def test_key_of_any_format_is_hidden_in_errors(monet_run, pond, monkeypatch):
    from monetlib import api
    from conftest import FakeClient
    monkeypatch.setenv("GEMINI_API_KEY", "AQ.other-format-1234")
    monkeypatch.setattr(api, "client", lambda key: FakeClient(error=ConnectionError(f"bad header {key}")))
    code, out = monet_run("make", "--image", "pond", "--count", 1)
    assert code == 4 and "other-format" not in str(out) and "[key]" in out["error"]
    assert "other-format" not in str(pond.recipe("v1"))


def test_key_is_hidden_in_a_fault_of_monet_itself(pond, monkeypatch, capsys):
    from monetlib import api
    monkeypatch.setenv("GEMINI_API_KEY", "AQ.other-format-1234")

    def broken(key):
        raise ValueError(f"odd {key}")
    monkeypatch.setattr(api, "client", broken)
    assert main(["make", "--monet", str(pond.path.parent), "--image", "pond", "--count", "1"]) == 1
    shown = capsys.readouterr()
    assert "other-format" not in shown.out + shown.err and "[key]" in shown.out
