#!/usr/bin/env python3
"""Bedrock Launcher: Minecraft Bedrock on Linux via Waydroid inside Weston."""
import json, os, platform, queue, shutil, subprocess, threading, time, zipfile
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, messagebox

PKG = "com.mojang.minecraftpe"
SOCKET = "bedrock-weston"
CFG_DIR = Path.home() / ".config" / "bedrock-launcher"
CFG = CFG_DIR / "config.json"
BG, PANEL, FG, MUTED = "#1d2125", "#2a3036", "#f2f5f3", "#98a39d"
GRASS, GRASS_HI, DIRT = "#4c9a3f", "#5fb350", "#7a5236"


def run(cmd, timeout=60, env=None):
    try:
        p = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout, env=env)
        return p.returncode, (p.stdout + p.stderr).strip()
    except (OSError, subprocess.TimeoutExpired) as e:
        return 1, str(e)


def check_apk(path):
    """Return an error message, or None if the APK looks installable."""
    try:
        with zipfile.ZipFile(path) as z:
            names = z.namelist()
    except (OSError, zipfile.BadZipFile):
        return "That file isn't a readable APK."
    if "AndroidManifest.xml" not in names:
        return "This isn't a single APK (it may be an .apks/.xapk bundle)."
    abis = {n.split("/")[1] for n in names if n.startswith("lib/")}
    if not abis:
        return ("This APK has no game libraries. It is probably one part of a split APK. "
                "Choose a full (universal) APK.")
    if platform.machine() == "x86_64" and not abis & {"x86_64", "x86"}:
        if not messagebox.askyesno(
                "ARM-only APK",
                "This APK is for ARM, but your PC is x86_64. It only works if Waydroid "
                "has ARM translation (libndk or libhoudini).\n\nInstall anyway?"):
            return "Installation cancelled."
    return None


class Launcher:
    def __init__(self, root):
        self.root = root
        self.events = queue.Queue()
        self.weston = None
        self.busy = False
        self.cancel = threading.Event()
        try:
            self.cfg = json.loads(CFG.read_text())
        except (OSError, ValueError):
            self.cfg = {}
        self.build_ui()
        self.refresh()
        self.root.after(100, self.poll)
        root.protocol("WM_DELETE_WINDOW", self.quit)

    # ---------- UI ----------
    def build_ui(self):
        r = self.root
        r.title("BedrockOnLinux")
        r.geometry("480x470")
        r.resizable(False, False)
        r.configure(bg=BG)

        banner = tk.Canvas(r, width=480, height=72, bg=DIRT, highlightthickness=0)
        banner.pack()
        for x in range(0, 480, 12):  # pixel grass edge
            depth = 24 + (x * 7 % 5) * 6
            banner.create_rectangle(x, 0, x + 12, depth, fill=GRASS, width=0)

        def label(text, size, color, weight="normal", pady=4):
            w = tk.Label(r, text=text, bg=BG, fg=color, wraplength=420,
                         font=("DejaVu Sans", size, weight))
            w.pack(pady=pady)
            return w

        label("BedrockOnLinux", 22, FG, "bold", (28, 2))
        self.title = label("", 12, FG, pady=(18, 4))
        self.detail = label("", 10, MUTED)

        def button(cmd, bg, size, pad):
            return tk.Button(r, command=cmd, bg=bg, fg=FG, activebackground=GRASS_HI,
                             activeforeground=FG, disabledforeground=MUTED, bd=0,
                             relief="flat", cursor="hand2", padx=pad, pady=10,
                             font=("DejaVu Sans", size, "bold"))

        self.main_btn = button(None, GRASS, 15, 50)
        self.main_btn.pack(pady=20)
        self.apk_btn = button(self.choose_apk, PANEL, 10, 16)
        self.apk_btn.config(text="Install or update APK")
        self.apk_btn.pack()

        self.res = tk.StringVar(value=self.cfg.get("res", "1280x720"))
        row = tk.Frame(r, bg=BG)
        row.pack(side="bottom", pady=16)
        tk.Label(row, text="Window size", bg=BG, fg=MUTED).pack(side="left", padx=8)
        menu = tk.OptionMenu(row, self.res, "1024x576", "1280x720", "1600x900", "1920x1080")
        menu.config(bg=PANEL, fg=FG, activebackground=PANEL, activeforeground=FG,
                    highlightthickness=0, bd=0)
        menu.pack(side="left")

    def show(self, title, detail, text, command, apk=True):
        self.title.config(text=title)
        self.detail.config(text=detail)
        self.main_btn.config(text=text, command=command,
                             state="normal" if command else "disabled")
        self.apk_btn.config(state="normal" if apk else "disabled")

    def refresh(self):
        missing = [c for c in ("waydroid", "weston") if not shutil.which(c)]
        if missing:
            self.show("Missing: " + ", ".join(missing),
                      "Install with your package manager, then check again.",
                      "Check again", self.refresh, apk=False)
        elif not Path("/var/lib/waydroid/waydroid.cfg").exists():
            self.show("Set up Android first",
                      "Downloads the Android image. This needs your password and can take a while.",
                      "Set up Waydroid", lambda: self.start(self.init_waydroid), apk=False)
        elif not self.cfg.get("installed"):
            self.show("Welcome! Add your game",
                      "Choose the Minecraft APK from a copy you own.",
                      "Select APK", self.choose_apk)
        else:
            self.show("Ready to play", "The game opens in its own window.", "Play",
                      lambda: self.start(self.play))

    def save(self):
        self.cfg["res"] = self.res.get()
        CFG_DIR.mkdir(parents=True, exist_ok=True)
        CFG.write_text(json.dumps(self.cfg))

    # ---------- threading ----------
    def start(self, task, *args):
        if self.busy:
            return
        self.busy = True
        self.cancel.clear()
        self.save()
        self.size = self.res.get()  # read Tk variable on the UI thread
        self.status("Working…", "")

        def worker():
            error = None
            try:
                task(*args)
            except Exception as e:
                error = str(e)
            self.stop_session()
            self.events.put(("done", error))

        threading.Thread(target=worker, daemon=True).start()

    def status(self, title, detail):
        self.events.put(("status", (title, detail)))

    def poll(self):
        while not self.events.empty():
            kind, data = self.events.get()
            if kind == "status":
                self.show(*data, "Stop", self.cancel.set, apk=False)
            else:
                self.busy = False
                self.cfg = json.loads(CFG.read_text())
                self.refresh()
                if data and not self.cancel.is_set():
                    messagebox.showerror("Something went wrong", data)
        self.root.after(100, self.poll)

    # ---------- Waydroid / Weston ----------
    def ensure_service(self):
        if run(["systemctl", "is-active", "--quiet", "waydroid-container"])[0]:
            code, out = run(["pkexec", "systemctl", "start", "waydroid-container"], 120)
            if code:
                raise RuntimeError("Couldn't start the Waydroid service.\n" + out)

    def init_waydroid(self):
        self.status("Setting up Android…", "Enter your password if asked. Keep this window open.")
        code, out = run(["pkexec", "waydroid", "init"], 3600)
        if code:
            raise RuntimeError(out[-800:])

    def wait_for(self, test, seconds, what):
        end = time.time() + seconds
        while time.time() < end:
            if self.cancel.is_set():
                raise RuntimeError("Stopped.")
            if self.weston.poll() is not None:
                raise RuntimeError(f"Weston closed. See {CFG_DIR}/weston.log")
            if test():
                return
            time.sleep(1)
        raise RuntimeError(f"Timed out waiting for {what}. See logs in {CFG_DIR}")

    def boot(self):
        runtime = os.environ.get("XDG_RUNTIME_DIR")
        if not runtime:
            raise RuntimeError("XDG_RUNTIME_DIR isn't set. Run this from a desktop session.")
        self.status("Starting…", "Booting Android. The first boot can take a few minutes.")
        self.ensure_service()
        run(["waydroid", "session", "stop"])
        ini = CFG_DIR / "weston.ini"
        ini.write_text("[core]\nidle-time=0\n[shell]\npanel-position=none\nlocking=false\n")
        width, height = self.size.split("x")
        with open(CFG_DIR / "weston.log", "w") as log:
            self.weston = subprocess.Popen(
                ["weston", f"--socket={SOCKET}", f"--width={width}",
                 f"--height={height}", f"--config={ini}"],
                stdout=log, stderr=log)
        self.wait_for(lambda: (Path(runtime) / SOCKET).exists(), 20, "Weston")
        env = dict(os.environ, WAYLAND_DISPLAY=SOCKET, XDG_SESSION_TYPE="wayland")
        with open(CFG_DIR / "session.log", "w") as log:
            subprocess.Popen(["waydroid", "session", "start"], env=env, stdout=log, stderr=log)
        self.wait_for(lambda: run(["waydroid", "prop", "get", "sys.boot_completed"], 10)[1]
                      .endswith("1"), 300, "Android to boot")
        return env

    def installed(self):
        return PKG in run(["waydroid", "app", "list"])[1]

    def install(self, apk):
        self.boot()
        self.status("Installing Minecraft…", "Large APKs take a minute or two.")
        code, out = run(["waydroid", "app", "install", apk], 600)
        if code:
            raise RuntimeError(out[-800:])
        self.wait_for(self.installed, 180,
                      "the install. The APK may be incompatible or older than the installed game")
        self.cfg["installed"] = True
        self.save_from_worker()

    def save_from_worker(self):
        self.cfg["res"] = self.size
        CFG.write_text(json.dumps(self.cfg))

    def play(self):
        env = self.boot()
        if not self.installed():
            self.cfg["installed"] = False
            self.save_from_worker()
            raise RuntimeError("Minecraft isn't installed any more. Select the APK again.")
        ui = subprocess.Popen(["waydroid", "show-full-ui"], env=env,
                              stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        time.sleep(3)
        run(["waydroid", "app", "launch", PKG], env=env)
        self.status("Playing", "Close the game window or press Stop to quit.")
        while self.weston.poll() is None and not self.cancel.is_set():
            time.sleep(0.5)
        ui.poll()

    def stop_session(self):
        if not self.weston:
            return
        run(["waydroid", "session", "stop"])
        if self.weston.poll() is None:
            self.weston.terminate()
            try:
                self.weston.wait(5)
            except subprocess.TimeoutExpired:
                self.weston.kill()
        self.weston = None

    # ---------- actions ----------
    def choose_apk(self):
        path = filedialog.askopenfilename(title="Select the Minecraft APK",
                                          filetypes=[("Android package", "*.apk")])
        if not path:
            return
        error = check_apk(path)
        if error:
            messagebox.showerror("Can't use this file", error)
        else:
            self.start(self.install, path)

    def quit(self):
        if self.busy:
            if not messagebox.askyesno("Quit?", "Stop Minecraft and quit?"):
                return
            self.cancel.set()
        self.save()
        self.stop_session()
        self.root.destroy()


if __name__ == "__main__":
    CFG_DIR.mkdir(parents=True, exist_ok=True)
    window = tk.Tk()
    Launcher(window)
    window.mainloop()
