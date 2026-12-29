<img src="backend/assets/icon.png" alt="" width="72">

# Horastra

A weekly planner with an AI assistant. Describe what you need in plain words, look at the changes the assistant proposes, and apply the ones you like.

![A week in Horastra: tasks in several colors, bars that show how full each day is, and the backlog](docs/images/week.png)

Your tasks stay on your computer: there is no account and nothing is collected. The assistant works with a model on your own computer, or with a cloud one if you add its key.

> Horastra is a beta for Windows and Linux. If something does not work, please [open an issue](https://github.com/asperastra-dev/horastra/issues).

## What it does

- **Calendar.** A week or a single day with drag and drop, full screen (F11) and a list of tasks without a time.
- **Assistant.** It plans, moves tasks and gives advice. It tells apart "put it at 15:00" from "find me a good time" and says why it chose a time. You see its plan in your week first, and nothing changes until you confirm. You can refine a plan, stop a slow request and undo an applied plan.
- **Your limits.** Working hours, weekend days, hours of tasks per day, and a first and a last day for a task. The assistant reads those from phrases such as "after January 4".
- **Memory.** The assistant can remember lasting facts, such as when you study best. It suggests a note and you confirm it.
- **Recurring and fixed tasks.** Daily and weekly tasks, and tasks that neither dragging nor the AI can move.
- **Reminders.** The app waits next to the clock and tells you in time, for each task as early as you like.
- **Two designs,** Panel with bars that show how full each day is, and the plainer Classic, each in light and dark.
- **Export and import** of everything as a JSON file.

## Download

Get Horastra from the [releases](https://github.com/asperastra-dev/horastra/releases). It looks for a newer version once a day and installs it when you agree. You can switch that off under **Settings > General**.

### Windows

`Horastra-Setup-….exe` is for 64-bit Windows 10 and 11 and needs no administrator rights.

The installer is not signed with a paid certificate, so Windows may warn you the first time. When SmartScreen says that it protected your PC, choose **More info**, then **Run anyway**.

- Closing the window leaves the app next to the clock. Right-click its icon to quit.
- The window needs the Microsoft Edge WebView2 runtime, which Windows 11 already has. The installer tells you if it is missing.
- Remove the app under **Windows Settings > Apps**. It asks whether to delete your data too.

### Linux

`Horastra-x86_64.AppImage` is one file with everything in it, for 64-bit systems from 2022 or newer, such as Ubuntu 22.04, Debian 12 and Fedora 36. Put it into a folder of yours, allow it to run and open it:

```bash
chmod +x Horastra-x86_64.AppImage
./Horastra-x86_64.AppImage
```

- If it says that FUSE is missing, install `fuse3` with your package manager, or add `--appimage-extract-and-run` to the command.
- Reminders come only while the window is open. There is no tray icon and no autostart yet.
- To remove the app, delete the file. Your data is in `~/.local/share/horastra`.

## The AI model

Everything except the assistant works without a model. Choose the provider and model in the app under **Settings > AI model**.

**Local models** need no key and keep your schedule on your computer:

- **GGUF file**: choose the model file and `llama-server` from [llama.cpp](https://github.com/ggml-org/llama.cpp/releases). The app starts the model when you open the assistant and stops it after 15 minutes without use. Needs a recent llama.cpp build.
- [Ollama](https://ollama.com): install it and run `ollama pull qwen3.5:9b`. It takes about 7 GB of disk space, and a graphics card with 8 GB of memory makes it much faster. If you have many tasks, raise the context size by starting Ollama with `OLLAMA_CONTEXT_LENGTH=8192`, otherwise a long prompt may be cut.
- [LM Studio](https://lmstudio.ai): download a model and start its local server.

**Cloud models** (OpenAI, Google Gemini, Groq, Mistral, Anthropic Claude) need an API key. Paste it under **Settings > AI model**: Windows Credential Manager or the keyring of your Linux desktop keeps it encrypted, and it works at once. If your Linux has no keyring, put the key into `.env` in the data folder and restart. Your prompt and the relevant part of your schedule are sent to the provider you choose.

Small local models make more mistakes than cloud ones, so check a plan before you apply it.

## Your data

Your tasks and everything else you put into Horastra belong to you. Tasks are in `%LOCALAPPDATA%\Horastra\scheduler.db` on Windows and in `~/.local/share/horastra` on Linux. Keys are kept by the Windows Credential Manager or the keyring of your Linux desktop. The internet is used for the daily look for a newer version, and for the cloud model if you chose one.

## Run from source

You need [Python](https://www.python.org) 3.12 or newer and [Node.js](https://nodejs.org) 22 or newer. `run.bat` starts the app on Windows. On Linux it is `./run.sh`, on Ubuntu with these packages:

```bash
sudo apt install python3-venv python3-gi gir1.2-webkit2-4.1 libnotify-bin
```

- Without the GTK packages (`python3-gi`, `gir1.2-webkit2-4.1`) the script downloads Qt instead, which is much larger.

[docs/development.md](docs/development.md) explains the installer, the AppImage, the server without a window, the tests and the releases.

## Bugs and ideas

Please [open an issue](https://github.com/asperastra-dev/horastra/issues). If you would like to change the code of Horastra itself, please write first: that needs a separate agreement, see [CONTRIBUTING.md](CONTRIBUTING.md).

## License

[PolyForm Noncommercial 1.0.0](LICENSE) with one addition. The code is public, but Horastra is not open source. In short: use Horastra to plan your own time, also at work, read its code and change it for any noncommercial purpose. Selling it or making it part of a commercial product is not allowed. For a commercial license, write to asperastra.dev@gmail.com.

The libraries in the app keep their own licenses. They are in `THIRD-PARTY-LICENSES.txt` in the folder of the installed app. On Linux, `./Horastra-x86_64.AppImage --appimage-extract` unpacks that folder.
