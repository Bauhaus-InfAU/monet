"""Starts monet in its own Python environment and builds that environment when needed.

    python run.py --data FOLDER COMMAND ...

Only the standard library is used here, and nothing newer than Python 3.7, so that an old Python gets a clear message.
"""
import hashlib
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
WAIT = 300          # seconds to wait for another run that is building the environment


def python_in(venv):
    return venv / ("Scripts/python.exe" if os.name == "nt" else "bin/python")


def build(venv, requirements):
    subprocess.run([sys.executable, "-m", "venv", str(venv)], check=True)
    subprocess.run([str(python_in(venv)), "-m", "pip", "install", "--quiet", "--disable-pip-version-check",
                    "-r", str(requirements)], check=True)


def take(file):
    """Lock a file. The system frees the lock when this process ends, also when it is killed."""
    file.seek(0)
    try:
        if os.name == "nt":
            import msvcrt
            msvcrt.locking(file.fileno(), msvcrt.LK_NBLCK, 1)
        else:
            import fcntl
            fcntl.flock(file, fcntl.LOCK_EX | fcntl.LOCK_NB)
        return True
    except OSError:
        return False


def ensure_env(data, requirements):
    """The environment's Python. Builds it on first use and after the requirements changed."""
    venv = data / "venv"
    mark = venv / ".monet-requirements"
    wanted = hashlib.sha256(requirements.read_bytes()).hexdigest()

    def ready():
        return python_in(venv).exists() and mark.exists() and mark.read_text() == wanted

    if ready():
        return python_in(venv)
    data.mkdir(parents=True, exist_ok=True)
    with open(str(data / ".setup-lock"), "a+") as lock:
        end = time.time() + WAIT
        while not take(lock):
            if time.time() >= end:
                raise RuntimeError("Another run is still setting up monet. Please try again in a few minutes.")
            time.sleep(1)
        if not ready():
            print("Setting up monet once. This takes a minute or two.", flush=True)
            shutil.rmtree(str(venv), ignore_errors=True)
            build(venv, requirements)
            mark.write_text(wanted)             # last, so that an interrupted setup is repeated
    return python_in(venv)


def main(argv):
    if sys.version_info[:2] < (3, 11):
        print("Monet needs Python 3.11 or newer. This is %d.%d." % tuple(sys.version_info[:2]))
        return 2
    if len(argv) < 3 or argv[0] != "--data" or not argv[1] or "${" in argv[1]:
        print("Monet was started without its data folder. Expected: run.py --data FOLDER COMMAND ...")
        return 2
    try:
        python = ensure_env(Path(argv[1]), HERE / "requirements.txt")
    except subprocess.CalledProcessError:
        print("Monet could not install its libraries. Either there is no internet connection, or this Python (%d.%d) is "
              "newer than monet knows. Python 3.11 to 3.15 work. The lines above say more." % tuple(sys.version_info[:2]))
        return 2
    except RuntimeError as e:
        print(e)
        return 2
    env = dict(os.environ, PYTHONUTF8="1", PYTHONPATH=str(HERE))
    return subprocess.run([str(python), "-m", "monetlib.cli"] + argv[2:], env=env).returncode


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
