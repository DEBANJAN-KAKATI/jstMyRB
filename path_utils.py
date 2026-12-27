"""Where the app reads its bundled files and writes its data."""
import os
import shutil
import sys

DATA_FILES = ("profile_store.json", "resume_agent.db", "settings.json")


def get_base_dir() -> str:
    """The app folder, or the folder holding the .exe in a PyInstaller build."""
    if getattr(sys, "frozen", False):
        return os.path.dirname(sys.executable)
    return os.path.dirname(os.path.abspath(__file__))


def get_bundle_dir() -> str:
    """The folder with static files, templates and the skill."""
    base = get_base_dir()
    if getattr(sys, "frozen", False) and not os.path.exists(os.path.join(base, "static")):
        return getattr(sys, "_MEIPASS", base)
    return base


def is_serverless() -> bool:
    return bool(os.environ.get("VERCEL") or os.environ.get("AWS_LAMBDA_FUNCTION_NAME"))


def _writable(folder: str) -> bool:
    probe = os.path.join(folder, ".write_test")
    try:
        os.makedirs(folder, exist_ok=True)
        with open(probe, "w", encoding="utf-8") as handle:
            handle.write("1")
        os.remove(probe)
        return True
    except OSError:
        return False


def get_writable_dir(subfolder: str = "data") -> str:
    """A folder the app can write to.

    JSTMYRB_HOME moves it (the tests use this). On read-only hosts it falls back to
    /tmp, copying in any data files that were deployed with the app.
    """
    home = os.environ.get("JSTMYRB_HOME")
    if home:
        target = os.path.join(home, subfolder)
        os.makedirs(target, exist_ok=True)
        return target
    local = os.path.join(get_base_dir(), subfolder)
    if not is_serverless() and _writable(local):
        return local

    target = os.path.join("/tmp", "resume_agent", subfolder)
    os.makedirs(target, exist_ok=True)
    if subfolder == "data":
        for name in DATA_FILES:
            source, copy = os.path.join(get_bundle_dir(), "data", name), os.path.join(target, name)
            if os.path.exists(source) and not os.path.exists(copy):
                shutil.copy2(source, copy)
    return target
