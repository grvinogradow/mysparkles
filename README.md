<div align="center">

<img src="assets/icon.svg" width="96" height="96" alt="mySparkles">

# mySparkles

**Run local GGUF models from the Windows system tray.**

![Windows](https://img.shields.io/badge/Windows-0078D4?style=flat-square)
![Python 3.10+](https://img.shields.io/badge/Python-3.10%2B-3776AB?style=flat-square)
[![llama.cpp](https://img.shields.io/badge/backend-llama.cpp-475569?style=flat-square)](https://github.com/ggml-org/llama.cpp)
[![AGPL-3.0](https://img.shields.io/badge/license-AGPL--3.0-16865C?style=flat-square)](LICENSE)

[Download for Windows x64](../../releases/latest) &nbsp;·&nbsp; [Quick start](#quick-start) &nbsp;·&nbsp; [Configuration](#configuration) &nbsp;·&nbsp; [Logs](#logs) &nbsp;·&nbsp; [Development](#development)

</div>

Start a model, open its web interface, and release its memory when you're done.
Each model runs in its own `llama-server.exe` process with its own port.
You can keep several models running and stop them independently.

| Tray action | What it does |
| :--- | :--- |
| **mySparkles** | Shows the version, developer and licence. Open GitHub or report an issue. |
| **Load** | Starts the selected server, showing its console unless **Show llama terminal** is off. |
| **Open in browser** | Opens the running model's web UI using its launch address. |
| **Unload** | Requests a graceful shutdown, then forces a stop if the server times out. |
| **Settings** | Toggles Start at Login and Show llama terminal, opens the settings files and the logs directory. |
| **Exit** | Stops all servers started by this instance and closes the tray app. |

## Quick start

You'll need **Windows x64**, a [llama.cpp Windows build](https://github.com/ggml-org/llama.cpp/releases)
for your hardware, and at least one GGUF model. Python is included in the release.

### 1. Install the app

Download `mySparkles-vX.Y.Z-windows-x64.zip` from the [latest release](../../releases/latest)
and extract the **entire** archive. Keep `data/` next to `mySparkles.exe`.

<details>
<summary>Optional: verify the download in PowerShell</summary>

Download the matching `.zip.sha256` file into the same directory. Replace the
example version with the one you downloaded.

```powershell
$zip = "mySparkles-v0.2.0-windows-x64.zip"
(Get-FileHash $zip -Algorithm SHA256).Hash -eq (Get-Content "$zip.sha256").Split(" ")[0]
```

The result should be `True`.

</details>

### 2. Add your files and launch

Create a `llama` folder next to `mySparkles.exe` and extract `llama-server.exe`
and its DLLs there. Place your GGUF files in `weights/`, or use absolute paths
to an existing installation.

```text
mySparkles/
├── mySparkles.exe
├── data/
├── llama/
│   ├── llama-server.exe
│   └── ... DLLs
└── weights/
    └── chat.gguf
```

Double-click **mySparkles.exe**. The app starts in the Windows system tray.

### 3. Configure your models

On first launch, mySparkles creates your personal settings automatically.
Right-click the tray icon and choose **Settings → Edit models.yaml**. Replace the
example filenames with your own and remove unused entries. Use **Settings →
Edit settings.yaml** to change the server path. Relative paths start at the
directory containing `mySparkles.exe` (or `main.py` when running from source).
Restart mySparkles to apply your changes.

Right-click the tray icon, select a model, and choose **Load**. When the server
finishes loading the weights, choose **Open in browser** in the same submenu.

> **Tip:** The menu tracks the process. If the browser opens before the server
> is ready, wait for the console to report that it is listening, then refresh.

## Configuration

Settings and logs live outside the installation, in your Windows user profile.
Paste `%LOCALAPPDATA%\grvinogradow\mySparkles` into File Explorer to open it.

```text
mySparkles/
├── settings.yaml
├── models.yaml
└── Logs/
    └── mySparkles.log
```

The files in [`settings/defaults/`](settings/defaults/) are bundled templates.
Only missing files are created on startup. Existing user settings are preserved.

### Shared settings

[`settings.yaml`](settings/defaults/settings.yaml) · **Settings → Edit settings.yaml**

```yaml
llama:
  path: llama/llama-server.exe
  host: 0.0.0.0
  terminal: true
  arguments:
    -c: 8192
    --jinja: true
```

`0.0.0.0` listens on all IPv4 interfaces. Set `host: 127.0.0.1` for local-only
access. **Open in browser** uses `localhost` for both addresses.

**Settings → Show llama terminal** saves `llama.terminal` in `settings.yaml`.
It defaults to `true` and applies the next time you load a model.

### Per-model settings

[`models.yaml`](settings/defaults/models.yaml) · **Settings → Edit models.yaml**

```yaml
models:
  - name: Chat
    weights: weights/chat.gguf
    arguments:
      --port: 8081
      -c: 16384
    notes:
      Quantization: Q4_K_M

  - name: Code
    weights:
      - weights/code-00001-of-00002.gguf
      - weights/code-00002-of-00002.gguf
    arguments:
      --port: 8082
```

In this example, **Chat** opens at `http://localhost:8081` with a 16,384-token
context. **Code** opens at `http://localhost:8082` and inherits the shared 8,192-token context.

- Use a unique `name` and a distinct `--port` from `1` to `65535` for each server.
- For split models, list every part in order. The launcher checks all files and
  passes the first part to llama.cpp. Models with missing files are hidden.
- Model arguments override matching shared keys. `true` enables a flag;
  `false` or `null` removes it. Quote strings like `"on"` and `"off"`.
- Legacy argument lists are appended in order. Use mappings for key-based overrides.
- Optional `notes` appear in the model's tray submenu alongside its total weight size.

## Logs

mySparkles writes UTF-8 **DEBUG** logs to `Logs/mySparkles.log` in your profile. Files rotate
at **5 MiB**, with up to **five backups**. The log records configuration loading,
model launches, process IDs, browser actions, and shutdowns. Each server's
own output stays in its console.

Open the folder with **Settings → Open logs directory**, or run:

```powershell
Get-Content "$env:LOCALAPPDATA\grvinogradow\mySparkles\Logs\mySparkles.log" -Tail 30 -Wait
```

| Symptom | Where to look |
| :--- | :--- |
| A model is missing | Check the log for skipped models and verify every weight path. |
| A server exits immediately | Check the exit code, server arguments, DLLs, and port availability. |
| Notepad opens at startup | Correct the indicated YAML file. The log contains the configuration error. |

## Development

To run from source, install Python 3.10+ with Tkinter and open PowerShell in the repository root.

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
.\.venv\Scripts\python.exe -m pytest -q
.\.venv\Scripts\python.exe main.py
```

The pytest suite covers YAML loading, command construction, process management,
tray actions, and log rotation. It uses temporary files and short-lived Python
processes, so you don't need a GPU, model weights, or llama.cpp to run it.

## License

[GNU Affero General Public License v3.0](LICENSE)
