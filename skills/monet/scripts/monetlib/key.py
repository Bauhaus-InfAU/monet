"""Finding the Google API key. The key itself is never printed or written anywhere."""
import os
from pathlib import Path

from dotenv import dotenv_values

NAMES = ("GEMINI_API_KEY", "GOOGLE_API_KEY")


def find_key(start: Path) -> tuple[str, str] | None:
    """The key and where it was found: environment, then .env from the monet folder upwards, then the home folder."""
    for name in NAMES:
        if os.environ.get(name):
            return os.environ[name], f"environment variable {name}"
    start = Path(start).resolve()
    for file in [folder / ".env" for folder in (start, *start.parents)] + [Path.home() / ".monet" / ".env"]:
        if file.is_file():
            values = dotenv_values(file)
            for name in NAMES:
                if values.get(name):
                    return values[name], str(file)
    return None
