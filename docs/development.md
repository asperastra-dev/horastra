# Development

- **Backend:** Python, FastAPI, SQLAlchemy, SQLite
- **Frontend:** React, TypeScript, Vite, Tailwind CSS, Zustand
- **Window:** pywebview, packed with PyInstaller, and with Inno Setup on Windows

You need Python 3.12 or newer and Node.js 22 or newer. `run.bat` and `run.sh` build the interface and start the app with the latest changes. They close a copy that is already running.

## Without a window

### Backend

```bash
cd backend
python -m venv .venv
source .venv/bin/activate      # Windows: .venv\Scripts\activate
pip install -r requirements.txt
cp .env.example .env           # needed only for cloud AI models
uvicorn app.main:app --reload
```

The API runs at http://localhost:8000, with interactive docs at http://localhost:8000/docs. Data is stored in `backend/data/scheduler.db`.

### Frontend

```bash
cd frontend
npm install
npm run dev
```

Open http://localhost:5173. To use an API at another address, set `VITE_API_URL`, for example `http://localhost:9000/api`.

Keys for cloud models go into `backend/.env`. The API has no authentication: run it on your own machine and do not expose it to the internet.

## Tests

```bash
# Backend tests
cd backend
pip install -r requirements-dev.txt
python -m pytest

# Frontend checks
cd frontend
npm run lint
npm run build
```

`backend/check_tasks.py` prints the stored tasks. `backend/clear_database.py` deletes all tasks and recurring templates after a confirmation.

## Installer

`build-windows.bat` makes `backend/dist/Horastra-Setup-<version>.exe`. It also needs [Inno Setup](https://jrsoftware.org/isinfo.php) 6.7 or newer. The [desktop app workflow](../.github/workflows/desktop-app.yml) builds the same installer on GitHub, installs it, checks the app and removes it. It runs on every push to `main`, for a version tag and by hand.

## AppImage

`build-linux.sh` makes `backend/dist/Horastra-x86_64.AppImage` on Ubuntu, and the same workflow does it on GitHub. The app runs only on systems that are at least as new as the one that built it, so take the file for a release from GitHub, where that is Ubuntu 22.04.

The window is Qt. `backend/linux_packing.py` leaves out the parts of Qt that the app does not need and those that are only under the GPL. It also lists the libraries that every Linux desktop has itself.

## Licenses of the libraries

`backend/third_party.py` writes the licenses of everything in the app into `THIRD-PARTY-LICENSES.txt` during the build. The build stops when a library has no license text or has a GPL-like license. Add a missing text to `backend/licenses/`. Before you allow a GPL-like license, check that the app may still have its own license and be sold. Qt is under the LGPL: it must stay in separate files that people can replace, see `backend/licenses/qt.txt`.

## Release

1. Raise `VERSION` in `backend/app/version.py` and commit it. The exe, the installer and the look for updates use it.
2. Push a tag with the same version, for example `git tag v0.2.0` and `git push origin v0.2.0`.
3. The workflow makes a draft release with the installer, the AppImage and the license. Nobody sees it, and no copy of the app hears of it, until someone presses **Publish** on GitHub.

### A new license

When `LICENSE` changes, there is nothing more to do. The app compares the `LICENSE` file of the new release with its own, and if they differ, it installs the update only after the user has accepted the new terms. This also works for people who skip a version. So never remove that file from a release: without it the app asks too. Even a corrected typo counts as a change. Versions before 0.1.2 do not ask.

### How the app finds it

The app looks for updates at `RELEASES_URL` in `backend/app/version.py`. Before 1.0 it also offers versions marked as pre-release. It compares the download with the SHA-256 checksum that GitHub shows for the file. On Linux the new file takes the place of the old one, so never change the name `Horastra-x86_64.AppImage`. Never change `AppId` in `backend/installer.iss`: a new version finds the installed one by it.
