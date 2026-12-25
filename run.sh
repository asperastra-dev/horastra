#!/usr/bin/env bash
# Starts the desktop app from the source code on Linux. Needs Python 3.12+ and Node.js 22+.
set -euo pipefail
cd "$(dirname "$0")"

# nvm makes Node.js known only to interactive shells
if [ -s "${NVM_DIR:-$HOME/.nvm}/nvm.sh" ]; then
    set +eu
    . "${NVM_DIR:-$HOME/.nvm}/nvm.sh"
    set -eu
fi
# In WSL npm may be the one of Windows, which cannot build here
case "$(command -v npm || true)" in
    "" | /mnt/?/*) echo "Node.js 22 or newer for Linux is needed, see https://nodejs.org" >&2; exit 1 ;;
esac

echo "[1/3] Building the interface"
(cd frontend && npm install --no-audit --no-fund --loglevel error && npm run build)

echo "[2/3] Checking Python packages"
cd backend
python=.venv-linux/bin/python
if [ ! -x .venv-linux/bin/pip ]; then
    # The packages of the system may have GTK, which is much smaller than Qt
    python3 -m venv --clear --system-site-packages .venv-linux || {
        echo "Install the venv module first, on Ubuntu: sudo apt install python3-venv" >&2
        exit 1
    }
fi
"$python" -m pip install -q --disable-pip-version-check -r requirements.txt "pywebview>=6.2"
if ! "$python" -c "import gi; gi.require_version('Gtk', '3.0'); gi.require_version('WebKit2', '4.1')" 2>/dev/null; then
    # PySide6 and not PyQt6: that one is under the GPL
    "$python" -m pip install -q --disable-pip-version-check "pywebview[pyside6]>=6.2"
fi
command -v notify-send >/dev/null || echo "Reminders need notify-send, on Ubuntu: sudo apt install libnotify-bin"

echo "[3/3] Starting the app"
exec "$python" desktop.py --replace "$@"
