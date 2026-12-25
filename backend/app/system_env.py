"""The environment for other programs, such as llama-server, the browser and the installer of an update."""
import os
import sys


def _get_clean_env() -> dict[str, str]:
    env = {name: value for name, value in os.environ.items() if not name.startswith("_PYI_")}
    if getattr(sys, "frozen", False) and sys.platform != "win32":
        # The packed app looks for its own libraries here. Other programs would get those too, and fail
        env.pop("LD_LIBRARY_PATH", None)
        original = env.pop("LD_LIBRARY_PATH_ORIG", None)
        if original is not None:
            env["LD_LIBRARY_PATH"] = original
    return env


# Without what the app and its packing add. desktop.py imports this before it adds anything
CLEAN_ENV = _get_clean_env()
