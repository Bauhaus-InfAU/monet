"""Finding the Google API key. The key itself is never printed or written anywhere."""
import io
import os
import re
from pathlib import Path

from dotenv import dotenv_values

from .store import read_text

NAMES = ("GEMINI_API_KEY", "GOOGLE_API_KEY")


def _folders(start: Path) -> list[Path]:
    start = Path(start).resolve()
    return [start, *start.parents, Path.home() / ".monet"]


def hint(start: Path) -> str:
    """Notepad saves .env as .env.txt, and Windows does not show that ending."""
    for file in (folder / ".env.txt" for folder in _folders(start)):
        if file.is_file():
            return f"There is a file called .env.txt: {file}. Its name has to be .env, without .txt at the end."
    return ""


_found: set[str] = set()


def hide(text: str) -> str:
    """Text without any key, for messages and recipes."""
    for key in _found:
        text = text.replace(key, "[key]")
    return re.sub(r"AIza[\w-]+", "[key]", text)


def _find(start: Path) -> tuple[str, str] | None:
    """The key and where it was found: environment, then .env from the monet folder upwards, then the home folder."""
    for name in NAMES:
        if os.environ.get(name):
            return os.environ[name], f"environment variable {name}"
    for file in (folder / ".env" for folder in _folders(start)):
        if file.is_file():
            values = dotenv_values(stream=io.StringIO(read_text(file)))
            for name in NAMES:
                if values.get(name):
                    return values[name], str(file)
    return None


def find_key(start: Path) -> tuple[str, str] | None:
    """The key and where it was found. The key itself is never shown, see `hide`."""
    found = _find(start)
    if found:
        _found.add(found[0])
    return found
