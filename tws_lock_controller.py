#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
TWS Lock Controller
===================
Kunci layar Windows (setara Win+L) lewat gestur earbuds TWS, misalnya double-tap,
dan otomatis mati saat earbuds itu bukan output audio aktif (headset / IEM biasa).

Cara kerja singkat
------------------
* Gestur di earbuds (double-tap dll.) dikirim lewat Bluetooth sebagai "media key"
  (next track, previous track, play/pause, dst.). Atur gestur mana yang
  mengirim tombol apa lewat aplikasi Soundcore.
* Program ini menangkap media key itu secara global lalu menjalankan aksi
  yang kamu tentukan di tws_config.json (default: kunci layar).
* Bindings hanya aktif saat TWS terdeteksi sebagai output suara Windows.
  Saat kamu pindah ke headset/IEM biasa, tombol media kembali normal.
* Tombol toggle (default Ctrl+Alt+F12) mematikan/menyalakan fitur secara manual.
* Edit tws_config.json kapan saja: perubahan dibaca otomatis tanpa restart.

Pemasangan : pip install keyboard pycaw comtypes
Jalankan   : python tws_lock_controller.py
Bantuan    : python tws_lock_controller.py --help
"""

from __future__ import annotations

import argparse
import ctypes
import json
import logging
import logging.handlers
import os
import subprocess
import sys
import threading
import time
from pathlib import Path

try:
    import keyboard  # pip install keyboard
except ImportError:  # pragma: no cover
    sys.exit("Modul 'keyboard' belum terpasang.\nJalankan: pip install keyboard pycaw comtypes")

log = logging.getLogger("tws")

BASE_DIR = Path(__file__).resolve().parent
DEFAULT_CONFIG_PATH = BASE_DIR / "tws_config.json"
LOG_PATH = BASE_DIR / "tws_controller.log"
MUTEX_NAME = "Local\\TWSLockController"

DEFAULT_CONFIG = {
    "_help": [
        "device_keywords: potongan nama perangkat audio yang dianggap TWS. Cek nama aslinya: python tws_lock_controller.py --devices",
        "require_default_output: true = aktif hanya jika TWS menjadi output suara utama Windows",
        "toggle_hotkey: tombol untuk menyalakan/mematikan fitur secara manual (misal saat pakai headset/IEM)",
        "quit_hotkey: tombol untuk menutup program (berguna kalau jalan di background)",
        "bindings[].trigger: tombol/kombinasi yang dikirim earbuds. Cek dengan: python tws_lock_controller.py --listen",
        "  nama umum: 'next track', 'previous track', 'play/pause media', 'stop media', 'volume up', 'volume down'",
        "bindings[].action: lock | hotkey (butuh 'keys', mis. 'win+d') | run (butuh 'command') | toggle",
        "bindings[].suppress: true = tombol tidak diteruskan ke pemutar musik saat fitur aktif",
        "bindings[].cooldown_sec: jeda minimum antar pemicu; bindings[].enabled: false untuk menonaktifkan satu baris",
    ],
    "device_keywords": ["R560i", "soundcore"],
    "require_default_output": True,
    "poll_interval_sec": 2.0,
    "start_enabled": True,
    "beep_feedback": True,
    "toggle_hotkey": "ctrl+alt+f12",
    "quit_hotkey": "ctrl+alt+shift+f12",
    "bindings": [
        {
            "trigger": "next track",
            "action": "lock",
            "suppress": True,
            "cooldown_sec": 1.5,
            "enabled": True,
        },
        {
            "trigger": "previous track",
            "action": "hotkey",
            "keys": "win+d",
            "suppress": True,
            "cooldown_sec": 1.0,
            "enabled": False,
        },
        {
            "trigger": "play/pause media",
            "action": "run",
            "command": "notepad.exe",
            "suppress": False,
            "cooldown_sec": 1.0,
            "enabled": False,
        },
    ],
}


# --------------------------------------------------------------------------- #
# Konfigurasi
# --------------------------------------------------------------------------- #
def load_config(path: Path) -> dict:
    """Baca config; buat file default jika belum ada."""
    if not path.exists():
        path.write_text(json.dumps(DEFAULT_CONFIG, indent=2, ensure_ascii=False), encoding="utf-8")
        log.info("Config default dibuat: %s", path)
        return json.loads(json.dumps(DEFAULT_CONFIG))
    raw = json.loads(path.read_text(encoding="utf-8"))
    return {**DEFAULT_CONFIG, **raw}


def _mtime(path: Path) -> float:
    try:
        return path.stat().st_mtime
    except OSError:
        return 0.0


# --------------------------------------------------------------------------- #
# Deteksi perangkat audio (Windows Core Audio lewat pycaw)
# --------------------------------------------------------------------------- #
def list_endpoints() -> list[dict]:
    """Semua endpoint audio Windows: [{'id', 'name', 'active'}]."""
    from pycaw.pycaw import AudioUtilities

    result = []
    for dev in AudioUtilities.GetAllDevices():
        state = getattr(dev, "state", None)
        state_name = str(getattr(state, "name", state)).lower()
        result.append(
            {
                "id": dev.id,
                "name": getattr(dev, "FriendlyName", None) or "",
                "active": state_name == "active",
            }
        )
    return result


def default_render_id() -> str:
    """ID endpoint output suara default Windows (speaker/headphone yang sedang dipakai)."""
    import comtypes
    from pycaw.pycaw import IMMDeviceEnumerator

    clsid_enumerator = comtypes.GUID("{BCDE0395-E52F-46B8-A71B-FF0F19D5A81D}")
    enumerator = comtypes.CoCreateInstance(
        clsid_enumerator, IMMDeviceEnumerator, comtypes.CLSCTX_INPROC_SERVER
    )
    return enumerator.GetDefaultAudioEndpoint(0, 1).GetId()  # eRender, eMultimedia


def tws_connected(cfg: dict) -> bool:
    """True jika TWS (sesuai device_keywords) aktif, dan (opsional) jadi output utama."""
    keywords = [k.lower() for k in cfg.get("device_keywords", []) if k]
    if not keywords:
        return False
    hits = [
        e
        for e in list_endpoints()
        if e["active"] and any(k in e["name"].lower() for k in keywords)
    ]
    if not hits:
        return False
    if cfg.get("require_default_output", True):
        return default_render_id() in {e["id"] for e in hits}
    return True


# --------------------------------------------------------------------------- #
# Aksi
# --------------------------------------------------------------------------- #
def lock_workstation() -> None:
    """Kunci layar. Sama efeknya dengan Win+L (Win+L sendiri tidak bisa disimulasikan)."""
    if sys.platform != "win32":
        raise RuntimeError("Hanya untuk Windows")
    if not ctypes.windll.user32.LockWorkStation():
        raise ctypes.WinError()


def beep(kind: str) -> None:
    """Nada singkat: naik = fitur ON, turun = fitur OFF."""
    try:
        import winsound
    except ImportError:
        return
    pattern = [(880, 90), (1320, 120)] if kind == "on" else [(1320, 90), (660, 140)]
    try:
        for freq, ms in pattern:
            winsound.Beep(freq, ms)
    except RuntimeError:
        pass


# --------------------------------------------------------------------------- #
# Controller
# --------------------------------------------------------------------------- #
class Controller:
    def __init__(self, config_path: Path):
        self.config_path = config_path
        self.cfg = load_config(config_path)
        self.cfg_mtime = _mtime(config_path)

        self.user_enabled = bool(self.cfg.get("start_enabled", True))
        self.device_present = False

        self.stop_event = threading.Event()
        self.wake_event = threading.Event()

        self._core_handles: list = []
        self._binding_handles: list = []
        self._bindings_registered = False
        self._was_active: bool | None = None
        self._detect_error_logged = False

        self._last_fire: dict[str, float] = {}
        self._fire_lock = threading.Lock()

    # ---- status ----------------------------------------------------------- #
    @property
    def active(self) -> bool:
        return self.user_enabled and self.device_present

    # ---- dipanggil dari thread keyboard: hanya ubah flag, jangan hook/unhook ---- #
    def toggle(self) -> None:
        self.user_enabled = not self.user_enabled
        log.info("Toggle manual: fitur %s", "DINYALAKAN" if self.user_enabled else "DIMATIKAN")
        if self.cfg.get("beep_feedback", True):
            threading.Thread(
                target=beep, args=("on" if self.user_enabled else "off",), daemon=True
            ).start()
        self.wake_event.set()

    def quit(self) -> None:
        log.info("Keluar diminta lewat hotkey")
        self.stop_event.set()
        self.wake_event.set()

    def _fire(self, binding: dict) -> None:
        key = str(binding.get("trigger"))
        cooldown = float(binding.get("cooldown_sec", 1.0))
        now = time.monotonic()
        with self._fire_lock:
            if now - self._last_fire.get(key, -1e9) < cooldown:
                return
            self._last_fire[key] = now
        threading.Thread(target=self._execute, args=(binding,), daemon=True).start()

    def _execute(self, binding: dict) -> None:
        action = str(binding.get("action", "lock")).lower()
        trigger = binding.get("trigger")
        try:
            if action == "lock":
                lock_workstation()
                log.info("Layar dikunci (trigger: %s)", trigger)
            elif action == "hotkey":
                keyboard.send(binding["keys"])
                log.info("Kirim hotkey '%s' (trigger: %s)", binding["keys"], trigger)
            elif action == "run":
                subprocess.Popen(binding["command"], shell=True)
                log.info("Jalankan '%s' (trigger: %s)", binding["command"], trigger)
            elif action == "toggle":
                self.toggle()
            else:
                log.error("Aksi tidak dikenal: %r (trigger: %s)", action, trigger)
        except Exception as exc:  # noqa: BLE001
            log.error("Aksi '%s' gagal: %s", action, exc)

    # ---- registrasi hotkey (hanya dari main loop) ------------------------- #
    def _register_core(self) -> None:
        for name, func in (("toggle_hotkey", self.toggle), ("quit_hotkey", self.quit)):
            combo = self.cfg.get(name)
            if not combo:
                continue
            try:
                self._core_handles.append(keyboard.add_hotkey(combo, func))
            except Exception as exc:  # noqa: BLE001
                log.error("%s '%s' tidak valid: %s", name, combo, exc)

    def _register_bindings(self) -> None:
        for binding in self.cfg.get("bindings", []):
            if not binding.get("enabled", True):
                continue
            trigger = binding.get("trigger")
            if not trigger:
                continue
            try:
                handle = keyboard.add_hotkey(
                    trigger,
                    self._fire,
                    args=(binding,),
                    suppress=bool(binding.get("suppress", False)),
                )
                self._binding_handles.append(handle)
            except Exception as exc:  # noqa: BLE001
                log.error("Trigger '%s' tidak valid: %s", trigger, exc)
        self._bindings_registered = True

    def _unregister_bindings(self) -> None:
        for handle in self._binding_handles:
            try:
                keyboard.remove_hotkey(handle)
            except Exception:  # noqa: BLE001
                pass
        self._binding_handles.clear()
        self._bindings_registered = False

    def _unregister_core(self) -> None:
        for handle in self._core_handles:
            try:
                keyboard.remove_hotkey(handle)
            except Exception:  # noqa: BLE001
                pass
        self._core_handles.clear()

    # ---- siklus utama ------------------------------------------------------ #
    def _poll_device(self) -> None:
        try:
            present = tws_connected(self.cfg)
        except Exception as exc:  # noqa: BLE001
            if not self._detect_error_logged:
                log.error("Gagal membaca perangkat audio: %s", exc)
                self._detect_error_logged = True
            return
        self._detect_error_logged = False
        if present != self.device_present:
            self.device_present = present
            log.info(
                "TWS %s",
                "terdeteksi sebagai output audio aktif" if present else "tidak aktif / bukan output utama",
            )

    def _sync(self) -> None:
        want = self.active
        if want and not self._bindings_registered:
            self._register_bindings()
        elif not want and self._bindings_registered:
            self._unregister_bindings()
        if want != self._was_active:
            self._was_active = want
            if want:
                log.info("Kunci via TWS: AKTIF")
            else:
                reason = "dimatikan manual" if not self.user_enabled else "TWS tidak terdeteksi"
                log.info("Kunci via TWS: NONAKTIF (%s)", reason)

    def _maybe_reload(self) -> None:
        mtime = _mtime(self.config_path)
        if mtime == self.cfg_mtime:
            return
        self.cfg_mtime = mtime
        try:
            new_cfg = load_config(self.config_path)
        except Exception as exc:  # noqa: BLE001
            log.error("Config tidak bisa dibaca, pakai yang lama: %s", exc)
            return
        self._unregister_bindings()
        self._unregister_core()
        self.cfg = new_cfg
        self._register_core()
        self._was_active = None  # paksa log status ulang
        log.info("Config dimuat ulang")

    def run(self) -> None:
        self._register_core()
        log.info(
            "%s berjalan. Toggle: %s | Keluar: %s | Config: %s",
            "TWS Lock Controller",
            self.cfg.get("toggle_hotkey"),
            self.cfg.get("quit_hotkey"),
            self.config_path,
        )
        while not self.stop_event.is_set():
            self._maybe_reload()
            self._poll_device()
            self._sync()
            interval = max(0.5, float(self.cfg.get("poll_interval_sec", 2.0)))
            self.wake_event.wait(interval)
            self.wake_event.clear()
        self._unregister_bindings()
        self._unregister_core()
        log.info("Berhenti.")


# --------------------------------------------------------------------------- #
# Perintah bantu
# --------------------------------------------------------------------------- #
def cmd_devices(cfg: dict) -> None:
    endpoints = list_endpoints()
    try:
        default_id = default_render_id()
    except Exception:  # noqa: BLE001
        default_id = None
    keywords = [k.lower() for k in cfg.get("device_keywords", []) if k]
    print("Perangkat audio Windows  (* = output default, [ON] = aktif)\n")
    for e in sorted(endpoints, key=lambda x: (not x["active"], x["name"].lower())):
        status = "[ON] " if e["active"] else "[off]"
        star = "*" if e["id"] == default_id else " "
        match = "   <== cocok dengan device_keywords" if any(k in e["name"].lower() for k in keywords) else ""
        print(f" {status} {star} {e['name']}{match}")
    print("\nJika earbuds-mu tidak bertanda 'cocok', ubah device_keywords di config.")


def cmd_listen() -> None:
    print("Mode dengar: ketuk/tekan earbuds-mu. Tombol non-huruf akan tampil di sini.")
    print("Pakai nilai 'key' sebagai 'trigger' di config. Ctrl+C untuk berhenti.\n")

    def on_event(event) -> None:
        if event.event_type == "down" and len(event.name or "") > 1:
            print(f"  key = '{event.name}'   (scan_code {event.scan_code})")

    keyboard.hook(on_event)
    try:
        while True:
            time.sleep(0.5)
    except KeyboardInterrupt:
        print("\nSelesai.")


def cmd_autostart(action: str, config_path: Path) -> None:
    startup = (
        Path(os.environ["APPDATA"]) / "Microsoft" / "Windows" / "Start Menu" / "Programs" / "Startup"
    )
    target = startup / "TWSLockController.vbs"
    if action == "remove":
        if target.exists():
            target.unlink()
            print(f"Autostart dihapus: {target}")
        else:
            print("Autostart belum terpasang.")
        return
    pyw = Path(sys.executable).with_name("pythonw.exe")
    exe = pyw if pyw.exists() else Path(sys.executable)
    script = Path(__file__).resolve()
    line = 'CreateObject("WScript.Shell").Run """%s"" ""%s"" --config ""%s""", 0, False' % (
        exe,
        script,
        config_path.resolve(),
    )
    target.write_text(line + "\r\n", encoding="mbcs")
    print(f"Autostart terpasang: {target}\nProgram akan jalan tersembunyi setiap login.")


def already_running() -> bool:
    if sys.platform != "win32":
        return False
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel32.CreateMutexW(None, False, MUTEX_NAME)
    return ctypes.get_last_error() == 183  # ERROR_ALREADY_EXISTS


def setup_logging() -> None:
    fmt = logging.Formatter("%(asctime)s  %(message)s", "%H:%M:%S")
    log.setLevel(logging.INFO)
    file_handler = logging.handlers.RotatingFileHandler(
        LOG_PATH, maxBytes=200_000, backupCount=1, encoding="utf-8"
    )
    file_handler.setFormatter(fmt)
    log.addHandler(file_handler)
    if sys.stdout is not None:  # None saat dijalankan lewat pythonw
        stream = logging.StreamHandler(sys.stdout)
        stream.setFormatter(fmt)
        log.addHandler(stream)


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Kunci layar Windows lewat gestur earbuds TWS (Soundcore), bindings bisa diubah bebas.",
        epilog="Tanpa opsi apa pun, program berjalan sebagai controller.",
    )
    parser.add_argument("--config", type=Path, default=DEFAULT_CONFIG_PATH, help="lokasi file config JSON")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--devices", action="store_true", help="tampilkan daftar perangkat audio & cek kecocokan keyword")
    mode.add_argument("--listen", action="store_true", help="tampilkan nama tombol yang dikirim earbuds saat diketuk")
    mode.add_argument("--autostart", choices=("install", "remove"), help="jalankan otomatis saat login Windows")
    args = parser.parse_args()

    if sys.platform != "win32":
        sys.exit("Program ini hanya untuk Windows.")
    if sys.stdout is not None and hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(errors="replace")
    setup_logging()

    if args.autostart:
        cmd_autostart(args.autostart, args.config)
        return
    if args.listen:
        cmd_listen()
        return

    try:
        import comtypes  # noqa: F401
        import pycaw.pycaw  # noqa: F401
    except ImportError:
        sys.exit("Modul 'pycaw'/'comtypes' belum terpasang.\nJalankan: pip install pycaw comtypes")

    cfg = load_config(args.config)
    if args.devices:
        cmd_devices(cfg)
        return

    if already_running():
        sys.exit("TWS Lock Controller sudah berjalan.")
    controller = Controller(args.config)
    try:
        controller.run()
    except KeyboardInterrupt:
        controller.stop_event.set()
        log.info("Dihentikan (Ctrl+C).")


if __name__ == "__main__":
    main()
