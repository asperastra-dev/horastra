#!/usr/bin/env bash
# Builds backend/dist/Horastra-x86_64.AppImage. Needs Ubuntu, Python 3.12+ and Node.js 22+.
# The app runs on systems that are at least as new as this one, so releases come from Ubuntu 22.04.
set -euo pipefail
cd "$(dirname "$0")"

RUNTIME_URL=https://github.com/AppImage/type2-runtime/releases/download/20251108/runtime-x86_64
RUNTIME_SHA256=2fca8b443c92510f1483a883f60061ad09b46b978b2631c807cd873a47ec260d

for tool in curl mksquashfs objdump; do
    command -v "$tool" >/dev/null || {
        echo "Install the tools first: sudo apt install binutils curl squashfs-tools" >&2
        exit 1
    }
done

echo "[1/4] Building the interface"
(cd frontend && npm ci --no-audit --no-fund --loglevel error && npm run build)

echo "[2/4] Installing Python packages"
cd backend
python=.venv-desktop-linux/bin/python
[ -x .venv-desktop-linux/bin/pip ] || "${PYTHON:-python3}" -m venv --clear .venv-desktop-linux
"$python" -m pip install -q --disable-pip-version-check -r requirements-desktop.txt

echo "[3/4] Packing the app"
"$python" -m PyInstaller --noconfirm --log-level ERROR desktop.spec
app=dist/Horastra
cp assets/icon.png "$app/horastra.png"
ln -s horastra.png "$app/.DirIcon"
ln -s Horastra "$app/AppRun"
cat > "$app/horastra.desktop" <<'END'
[Desktop Entry]
Type=Application
Name=Horastra
Comment=Weekly planner with an AI assistant
Exec=Horastra
Icon=horastra
Categories=Office;Calendar;
Terminal=false
END

echo "[4/4] Making the AppImage"
runtime=build/appimage-runtime
[ -f "$runtime" ] || curl -fsSL --retry 3 -o "$runtime" "$RUNTIME_URL"
echo "$RUNTIME_SHA256  $runtime" | sha256sum --check --quiet || { rm "$runtime"; exit 1; }
rm -f build/app.squashfs
mksquashfs "$app" build/app.squashfs -root-owned -noappend -comp zstd -Xcompression-level 19 -quiet -no-progress
# An AppImage is this small program with the packed folder behind it
cat "$runtime" build/app.squashfs > dist/Horastra-x86_64.AppImage
chmod +x dist/Horastra-x86_64.AppImage

echo "Done: backend/dist/Horastra-x86_64.AppImage"
