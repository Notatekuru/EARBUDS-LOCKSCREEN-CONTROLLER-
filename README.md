<div align="center">

<img src="assets/earbuds-lock-controller-banner.svg" alt="Earbuds Lock Controller — gesture-driven Windows automation" width="100%">

# Earbuds Lock Controller

**Control Windows with your earbuds.** Map Bluetooth media-button gestures to useful desktop actions — including locking your PC — while keeping bindings active only when supported earbuds are selected as the audio output.

<p>
<img src="https://img.shields.io/badge/Platform-Windows-0078D4?style=for-the-badge&logo=windows&logoColor=white" alt="Windows">
<img src="https://img.shields.io/badge/Language-Python-3776AB?style=for-the-badge&logo=python&logoColor=white" alt="Python">
<img src="https://img.shields.io/badge/Connection-Bluetooth-2867B2?style=for-the-badge&logo=bluetooth&logoColor=white" alt="Bluetooth">
<img src="https://img.shields.io/badge/Simulator-HTML5-E34F26?style=for-the-badge&logo=html5&logoColor=white" alt="HTML simulator">
</p>

[Overview](#-overview) · [Features](#-features) · [Getting started](#-getting-started) · [Configuration](#-configuration) · [Simulator](#-interactive-simulator) · [Troubleshooting](#-troubleshooting)

</div>

---

## ✨ Overview

Earbuds Lock Controller is a Windows automation project built around a simple idea: many Bluetooth earbuds can send standard media-key events when you tap or press them. This project listens for those events and maps them to configurable Windows actions.

The Python controller checks the active Windows audio output before enabling earbud bindings. When you switch to laptop speakers or a regular wired headset, the controller can stop intercepting those gestures so your media controls behave normally.

> **Current device example:** the default configuration looks for device names containing `R560i` or `soundcore`. Other earbuds may work if Windows exposes their gestures as media-key events and their device name is configured correctly.

## 🚀 Features

- **Gesture-to-action bindings** — map media keys such as `next track`, `previous track`, and `play/pause media` to actions.
- **Active-output awareness** — optionally enable bindings only while a matching earbud is the default Windows audio output.
- **Configurable actions** — supported binding actions include `lock`, `hotkey`, `run`, and `toggle`.
- **Live configuration reload** — changes to `tws_config.json` are picked up automatically.
- **Manual enable/disable** — use the configurable toggle hotkey.
- **Device and key discovery** — inspect audio devices with `--devices` and discover incoming key names with `--listen`.
- **Optional Windows startup** — install or remove a Startup-folder launcher from the command line.
- **Interactive browser simulator** — explore device switching, gestures, controller state, action bindings, and the configuration UI without connecting real earbuds.

## 🧭 How it works

<img src="assets/how-it-works.svg" alt="Gesture to media key to controller to Windows action workflow" width="100%">

1. Assign a gesture in your earbud companion app so it emits a media key.
2. Windows receives that key while the earbuds are connected.
3. The controller checks whether a matching earbud is the active output (when this requirement is enabled).
4. The matching configured binding runs its action.

## 🧰 Getting started

### Requirements

- Windows (the Python controller exits on non-Windows platforms).
- Python installed and available as `python` in Command Prompt or PowerShell.
- Bluetooth earbuds that expose their gestures as standard media-key events.
- A working Windows audio output device.

### 1. Get the project

```powershell
git clone https://github.com/Notatekuru/EARBUDS-LOCKSCREEN-CONTROLLER-.git
cd EARBUDS-LOCKSCREEN-CONTROLLER-
```

### 2. Install dependencies

```powershell
python -m pip install keyboard pycaw comtypes
```

### 3. Identify your earbud device

Connect your earbuds, then run:

```powershell
python tws_lock_controller.py --devices
```

If the device is not matched, edit the `device_keywords` list in the generated `tws_config.json` so an entry matches part of the exact Windows audio-device name.

### 4. Discover the media-key names

Run:

```powershell
python tws_lock_controller.py --listen
```

Tap the earbud controls and note the key names printed in the terminal. Press `Ctrl+C` to leave listening mode.

### 5. Start the controller

```powershell
python tws_lock_controller.py
```

The controller creates `tws_config.json` beside the script if it does not already exist. Review the bindings before relying on them.

## ⚙️ Configuration

The controller uses `tws_config.json`. The default configuration is created automatically on first run.

| Setting | Purpose |
| --- | --- |
| `device_keywords` | Partial device-name matches used to identify your earbuds. Defaults: `R560i`, `soundcore`. |
| `require_default_output` | When `true`, bindings are active only while a matching device is the default audio output. |
| `poll_interval_sec` | How often the controller checks audio-device state. Default: `2.0` seconds. |
| `start_enabled` | Whether the controller starts enabled. |
| `toggle_hotkey` | Manual enable/disable shortcut. Default: `Ctrl+Alt+F12`. |
| `quit_hotkey` | Exit shortcut. Default: `Ctrl+Alt+Shift+F12`. |
| `bindings` | Media-key triggers, actions, suppression, cooldown, and enabled state. |

### Default bindings

| Media-key trigger | Action | Default state |
| --- | --- | --- |
| `next track` | Lock the Windows workstation | Enabled |
| `previous track` | Send `Win+D` | Disabled |
| `play/pause media` | Run `notepad.exe` | Disabled |

Available binding action types:

- `lock` — lock the Windows workstation.
- `hotkey` — send a keyboard shortcut specified in `keys`.
- `run` — launch the configured command.
- `toggle` — toggle the controller state.

The `suppress` option controls whether a matched media key is withheld from the media player. `cooldown_sec` sets the minimum interval between repeated triggers, and `enabled` turns an individual binding on or off.

### Useful commands

```powershell
# List Windows audio devices and matching names
python tws_lock_controller.py --devices

# Listen for media-key events from your earbuds
python tws_lock_controller.py --listen

# Install a launcher in the current Windows user's Startup folder
python tws_lock_controller.py --autostart install

# Remove the Startup-folder launcher
python tws_lock_controller.py --autostart remove

# Use a configuration file at a custom path
python tws_lock_controller.py --config "C:\path\to\tws_config.json"
```

## 🖥️ Interactive simulator

**[▶ Launch the live browser simulator](https://earbuds-lockscreen-controller.vercel.app/simulator/)** — open the hosted simulator directly in your browser. No installation or download is required.

Prefer to run it locally? Open **[Simulator TWS Lock.html](Simulator%20TWS%20Lock.html)** in a modern browser.

The simulator lets you switch between laptop speakers, Soundcore R560i earbuds, and a wired headset; connect or disconnect the simulated earbuds; try single-, double-, and triple-tap gestures; observe the simulated Windows lock screen and controller status; and edit sample action bindings in the simulator UI.

The simulator is a front-end demonstration hosted on Vercel. It does **not** connect to Bluetooth, inspect real Windows audio devices, or lock your actual PC.

## 🔧 Troubleshooting

**My earbuds are connected, but the controller does not activate.**
- Run `python tws_lock_controller.py --devices`.
- Confirm the earbuds appear in the device list and that their name matches `device_keywords`.
- If required, make the earbuds the default Windows output device.

**A gesture does not trigger an action.**
- Run `python tws_lock_controller.py --listen` and check the exact key name emitted by the earbuds.
- Set that exact value as the binding's `trigger` in `tws_config.json`.
- Confirm the binding has `"enabled": true` and that the controller is active.

**A gesture still controls my music player.**
- Check the binding's `suppress` setting. When it is `false`, the media key may continue to the player.

**The controller cannot see the audio devices.**
- Confirm the dependencies installed successfully and that Windows recognizes the audio device.
- Re-run the device listing command from PowerShell or Command Prompt.

## 🔐 Safety notes

- Review every `run` command in your configuration before enabling it.
- Keep optional bindings disabled until you have tested them.
- The lock action locks your Windows session; save your work before testing it.
- This project relies on Windows media-key events. Earbud models and companion apps may expose different gestures or event names.
- The simulator is not a hardware or operating-system test.

## 🗺️ Project files

```text
.
├── tws_lock_controller.py       # Windows media-key controller
├── Simulator TWS Lock.html      # Interactive browser simulator
├── tws_config.json              # Generated on first controller run
└── assets/
    ├── earbuds-lock-controller-banner.svg
    └── how-it-works.svg
```

## 🤝 Contributing

Issues, reproducible bug reports, and pull requests are welcome. If you test a different earbud model, include the Windows audio-device name and media-key event names it emits (remove personal information first).

## 📄 License

No license file is currently included. All rights remain with the respective copyright holder unless a license is added to this repository.

---

<div align="center">

**Built for people who like small automations that make everyday devices more useful.**

<sub>Earbuds Lock Controller · Windows · Python</sub>
Made with ❤️ by Notatekuru

</div>
