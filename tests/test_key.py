import json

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
