# Setup

## Python

Monet needs Python 3.11 to 3.15 and nothing else. On first use it builds its own environment in the plugin's data folder, so it does not touch other Python packages. If Python is missing or too old, point the user to https://www.python.org/downloads/. On Windows, "Add python.exe to PATH" has to be ticked during the installation. Where it was not, `py -3` often works.

## The API key

1. Get a key at https://aistudio.google.com/apikey. Making images needs a key with billing turned on.
2. Write one line into a text file called `.env`:

       GEMINI_API_KEY=the-key

   The file goes into the project folder, or into the folder `.monet` in the user's home folder to use it for all projects.

Notepad on Windows may save the file as `.env.txt` without showing the ending. If `monet check` finds such a file, `hint` names it. The user then renames it.

Monet looks in this order: the environment variables `GEMINI_API_KEY` and `GOOGLE_API_KEY`, a `.env` in the monet folder or any folder above it, then `.monet/.env` in the home folder.

The user writes the key into the file. Never ask for it in the conversation, never open the file, never print it. `monet check` says where a key was found without showing it. If the project is a git repository, `.env` has to be in `.gitignore`.

## What goes to Google

- The view, the brief, the sketch and the reference pictures named for that image.
- For an edit, an adjustment, layers or enlarging: the finished version, for an edit also the mask, for layers also a marked copy if there is one.
- A picture of the user's own that is given to enlarge.

Nothing else from the project. Every request asks Google not to store it. Google's terms for the Gemini API apply.

Everything that was sent is kept in the image's folder under `_work/`, together with a recipe for every version.

## If Google no longer knows the model

Model name, prices and limits are in `scripts/monetlib/settings.py`. Nothing else has to change.
