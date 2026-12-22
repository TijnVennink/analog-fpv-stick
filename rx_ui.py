#!/usr/bin/env python3
"""Simple window for rx.py: adapter (FPV or Wi-Fi mode), channel, options, watch, record, channel ranking, laptop Wi-Fi."""
import json, os, queue, re, shutil, signal, subprocess, sys, threading, time
import tkinter as tk
from tkinter import ttk

HERE = os.path.dirname(os.path.abspath(__file__))
RX = os.path.join(HERE, "rx.py")
LINUX = sys.platform.startswith("linux")  # Wi-Fi and mode controls need nmcli and pkexec
RECDIR = os.path.join(HERE, "recordings")
REC_FLAG = os.path.join(RECDIR, ".on")  # rx.py records while this file exists
SETTINGS = os.path.join(HERE, "rx_ui.json")  # last channel, NTSC/PAL and picture options
MODE_TOOL = os.path.join(HERE, "tools", "stick_mode.sh")  # run as root through pkexec
BLOCK = "/etc/modprobe.d/zz-wifi-sdr-temp-blacklist.conf"  # present: Linux's driver is kept off the stick (FPV mode)
ICON = os.path.join(HERE, "icon", "analog-fpv-stick.png")
CHANNELS = {"R1": 5658, "R2": 5695, "R3": 5732, "R4": 5769, "R5": 5806, "R6": 5843, "R7": 5880, "R8": 5917}
OPTIONS = [  # (label, kp_live flag, on by default)
    ("Both antennas (diversity)", "--diversity", True),
    ("Hold lines torn by interference", "--hold-torn", True),
    ("Tune beside the channel", "--offset-tune", False),
    ("Comb filter", "--comb", False),
    ("Smooth lines", "--smooth", False),
    ("20 MS/s (less noise, maybe less sharp)", "--msps 20", False),
]


def sh(*cmd):
    """Run a short command, return its output (stdout + stderr)."""
    r = subprocess.run(cmd, capture_output=True, text=True)
    return (r.stdout + r.stderr).strip()


def nm_fields(line):
    """Split an `nmcli -t` line on ':' that is not escaped."""
    return [f.replace("\\:", ":") for f in re.split(r"(?<!\\):", line)]


def wifi_now():
    """(connection uuid, ssid, MHz) of the active Wi-Fi, or None."""
    for line in sh("nmcli", "-t", "-f", "UUID,TYPE", "con", "show", "--active").splitlines():
        f = nm_fields(line)
        if len(f) >= 2 and f[1] == "802-11-wireless":
            ssid = sh("nmcli", "-g", "802-11-wireless.ssid", "con", "show", f[0])
            m = re.search(r"channel \d+ \((\d+) MHz\)", sh("iw", "dev"))
            return f[0], ssid, int(m.group(1)) if m else 0
    return None


def stick_mode():
    """("fpv", "") while Linux's driver is blocked, else ("wifi", its network interface or "")."""
    if not LINUX:
        return "fpv", ""
    if os.path.exists(BLOCK):
        return "fpv", ""
    for n in sorted(os.listdir("/sys/class/net")):
        if os.path.realpath(f"/sys/class/net/{n}/device/driver").endswith("rtw88_8822bu"):
            return "wifi", n
    return "wifi", ""


def open_folder(path):
    os.makedirs(path, exist_ok=True)
    if os.name == "nt":
        os.startfile(path)
    else:
        subprocess.Popen(["open" if sys.platform == "darwin" else "xdg-open", path])


def wifi_band(band):
    """Set every saved profile of the current network to band ("bg" = 2.4 GHz only, "" = any), then reconnect."""
    w = wifi_now()
    if not w:
        return "No Wi-Fi connected."
    uuid, ssid, _ = w
    for line in sh("nmcli", "-t", "-f", "UUID,TYPE", "con", "show").splitlines():
        f = nm_fields(line)
        if len(f) >= 2 and f[1] == "802-11-wireless" and \
                sh("nmcli", "-g", "802-11-wireless.ssid", "con", "show", f[0]) == ssid:
            sh("nmcli", "con", "modify", f[0], "802-11-wireless.band", band)
    return sh("nmcli", "con", "up", uuid) or "reconnected"


class App:
    def __init__(self, root):
        self.root, self.proc, self.lines = root, None, queue.Queue()
        root.title("FPV receiver")
        pad = {"padx": 6, "pady": 3}

        # adapter
        f = ttk.LabelFrame(root, text="Adapter"); f.pack(fill="x", **pad)
        self.adapter = ttk.Label(f, text="?"); self.adapter.grid(row=0, column=0, sticky="w", **pad)
        ttk.Button(f, text="Check", command=lambda: self.job("check")).grid(row=0, column=1, **pad)
        ttk.Button(f, text="Switch to USB 3", command=lambda: self.job("usb3")).grid(row=0, column=2, **pad)
        self.mode = ttk.Label(f, text="?")
        self.mode_btn = ttk.Button(f, text="?", command=self.toggle_mode)
        if LINUX and shutil.which("pkexec"):
            self.mode.grid(row=1, column=0, sticky="w", **pad)
            self.mode_btn.grid(row=1, column=1, columnspan=2, sticky="ew", **pad)
        f.columnconfigure(0, weight=1)

        # channel and video
        f = ttk.LabelFrame(root, text="Channel"); f.pack(fill="x", **pad)
        self.chan = tk.StringVar(value="R4")
        ttk.Combobox(f, textvariable=self.chan, width=14,
                     values=[f"{k} {v}" for k, v in CHANNELS.items()]).pack(side="left", **pad)
        ttk.Label(f, text="(or type MHz)").pack(side="left")
        self.pal = tk.BooleanVar(value=False)
        ttk.Radiobutton(f, text="NTSC", variable=self.pal, value=False).pack(side="left", **pad)
        ttk.Radiobutton(f, text="PAL", variable=self.pal, value=True).pack(side="left")
        ttk.Button(f, text="Rank channels (30 s, drone off)",
                   command=lambda: self.job("channels", "30")).pack(side="right", **pad)

        # options
        f = ttk.LabelFrame(root, text="Picture options"); f.pack(fill="x", **pad)
        self.opts = []
        for i, (label, flag, on) in enumerate(OPTIONS):
            v = tk.BooleanVar(value=on); self.opts.append((v, flag))
            ttk.Checkbutton(f, text=label, variable=v).grid(row=i // 2, column=i % 2, sticky="w", **pad)

        # watch
        f = ttk.Frame(root); f.pack(fill="x", **pad)
        self.watch_btn = ttk.Button(f, text="Watch", command=self.toggle_watch); self.watch_btn.pack(side="left", **pad)
        self.rec_btn = ttk.Button(f, text="Record", command=self.toggle_rec, state="disabled")
        self.rec_btn.pack(side="left", **pad)
        ttk.Button(f, text="Recordings folder", command=lambda: open_folder(RECDIR)).pack(side="right", **pad)
        self.rec_label = ttk.Label(f, text="", foreground="red"); self.rec_label.pack(side="left", **pad)
        self.rec_start = None
        self.signal = ttk.Label(f, text="", font=("TkFixedFont", 11)); self.signal.pack(side="left", **pad)

        # laptop wi-fi
        f = ttk.LabelFrame(root, text="Laptop Wi-Fi")
        if LINUX and shutil.which("nmcli"):
            f.pack(fill="x", **pad)
        self.wifi = ttk.Label(f, text="?"); self.wifi.pack(side="left", **pad)
        ttk.Button(f, text="Allow 5 GHz again", command=lambda: self.wifi_button("")).pack(side="right", **pad)
        ttk.Button(f, text="Put this network on 2.4 GHz", command=lambda: self.wifi_button("bg")).pack(side="right", **pad)

        # log
        self.log = tk.Text(root, height=14, width=90, font=("TkFixedFont", 9)); self.log.pack(fill="both", expand=True, **pad)

        root.protocol("WM_DELETE_WINDOW", self.quit)
        self.load_settings()
        self.refresh_mode()
        if LINUX and shutil.which("nmcli"):
            self.refresh_wifi()
        self.job("check"); self.poll()

    # --- running rx.sh ---
    def job(self, *args):
        if args[0] != "check" and stick_mode()[1]:  # Linux's driver really holds the stick
            self.say("The stick is in Wi-Fi mode. Click 'Use as FPV receiver' first."); return
        self.run([sys.executable, "-u", RX, *args], "$ rx.py " + " ".join(args), args[0] == "watch")

    def run(self, cmd, title, watching=False):
        if self.proc:
            self.say("Busy: stop the running job first."); return
        self.say(title)
        own = {"creationflags": subprocess.CREATE_NEW_PROCESS_GROUP} if os.name == "nt" else \
              {"start_new_session": True}
        self.proc = subprocess.Popen(cmd, cwd=HERE, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                     text=True, errors="replace", **own)
        self.watching = watching
        self.watch_btn.config(text="Stop" if self.watching else "Watch")
        self.rec_btn.config(state="normal" if self.watching else "disabled")
        threading.Thread(target=self.read, args=(self.proc,), daemon=True).start()

    def read(self, p):
        for line in p.stdout:
            self.lines.put(line.rstrip())
        p.wait(); self.lines.put(None)

    def stop_job(self):
        if os.name == "nt":
            self.proc.send_signal(signal.CTRL_BREAK_EVENT)
        else:
            os.killpg(self.proc.pid, signal.SIGINT)

    def toggle_watch(self):
        if self.proc:
            self.stop_job(); return
        c = self.chan.get().split()
        mhz = str(CHANNELS.get(c[0], c[-1])) if c else ""
        if not mhz.isdigit():
            self.say("Pick a channel or type a frequency in MHz."); return
        self.save_settings()
        args = ["watch", mhz] + (["pal"] if self.pal.get() else []) + [a for v, fl in self.opts if v.get() for a in fl.split()]
        self.job(*args)

    def poll(self):
        try:
            while True:
                line = self.lines.get_nowait()
                if line is None:
                    self.proc = None; self.watch_btn.config(text="Watch"); self.say("(done)")
                    self.rec_stopped(); self.rec_btn.config(state="disabled"); self.refresh_mode(); continue
                self.handle(line)
        except queue.Empty:
            pass
        self.root.after(100, self.poll)

    def handle(self, line):
        if line.startswith("adapter:") or line.startswith("no adapter"):
            self.adapter.config(text=line)
        if line.startswith("best:"):
            best = line.split()[1]; self.chan.set(f"{best} {CHANNELS[best]}")
        if line.startswith('{"open"'):  # status once a second: show the signal, keep it out of the log
            try:
                s = json.loads(line); v = s["video"]
                self.signal.config(text=f"SNR {s.get('snr_db', 0):5.1f} dB   lock {v['lock']:.2f}   "
                                        f"{v['std']} {v['fps']} fps   dropped {s['dropped']}")
            except (ValueError, KeyError):
                pass
            return
        if "spectrum:" in line or line.startswith("devourer"):
            return  # too chatty for the log
        self.say(line)

    # --- stick mode: FPV receiver or normal Wi-Fi adapter ---
    def refresh_mode(self):
        m, iface = stick_mode()
        if m == "fpv":
            self.mode.config(text="Mode: FPV receiver")
            self.mode_btn.config(text="Use as Wi-Fi adapter")
        else:
            self.mode.config(text=f"Mode: Wi-Fi adapter ({iface}, pick a network in the Wi-Fi menu)" if iface
                             else "Linux's Wi-Fi driver is not blocked (it may take the stick when plugged in)")
            self.mode_btn.config(text="Use as FPV receiver")
        # the driver binds a moment after the switch: look again
        if m == "wifi" and not iface and not getattr(self, "mode_retry", False):
            self.mode_retry = True
            self.root.after(2000, self.retry_mode)

    def retry_mode(self):
        self.mode_retry = False; self.refresh_mode()

    def toggle_mode(self):
        to = "fpv" if stick_mode()[0] == "wifi" else "wifi"
        self.run(["pkexec", MODE_TOOL, to], f"$ pkexec stick_mode.sh {to}   (asks for your password)")

    # --- wi-fi ---
    def refresh_wifi(self):
        w = wifi_now()
        if not w:
            self.wifi.config(text="not connected"); return
        uuid, ssid, mhz = w
        band = "2.4 GHz" if 0 < mhz < 3000 else f"5 GHz ({mhz} MHz)" if mhz else "?"
        locked = sh("nmcli", "-g", "802-11-wireless.band", "con", "show", uuid) == "bg"
        self.wifi.config(text=f"{ssid}: {band}" + (", locked to 2.4 GHz" if locked else ""))

    def wifi_button(self, band):
        self.say(wifi_band(band)); self.root.after(4000, self.refresh_wifi)

    def say(self, text):
        self.log.insert("end", text + "\n"); self.log.see("end")

    # --- recording ---
    def toggle_rec(self):
        if self.rec_start:
            if os.path.exists(REC_FLAG):
                os.remove(REC_FLAG)
            self.rec_stopped()
        else:
            os.makedirs(RECDIR, exist_ok=True); open(REC_FLAG, "w").close()
            self.rec_start = time.time(); self.rec_btn.config(text="Stop recording"); self.rec_tick()

    def rec_stopped(self):
        self.rec_start = None; self.rec_btn.config(text="Record"); self.rec_label.config(text="")

    def rec_tick(self):
        if self.rec_start:
            t = int(time.time() - self.rec_start)
            self.rec_label.config(text=f"\u25cf REC {t // 60:02d}:{t % 60:02d}")
            self.root.after(500, self.rec_tick)

    # --- settings ---
    def load_settings(self):
        try:
            with open(SETTINGS) as f:
                st = json.load(f)
        except (OSError, ValueError):
            return  # first start, or a broken file: keep the defaults
        self.chan.set(st.get("channel", self.chan.get()))
        self.pal.set(bool(st.get("pal", self.pal.get())))
        for v, flag in self.opts:
            v.set(bool(st.get("options", {}).get(flag, v.get())))

    def save_settings(self):
        st = {"channel": self.chan.get(), "pal": self.pal.get(),
              "options": {flag: v.get() for v, flag in self.opts}}
        with open(SETTINGS, "w") as f:
            json.dump(st, f, indent=1)

    def quit(self):
        self.save_settings()
        if self.proc:
            self.stop_job()
        self.root.destroy()


if __name__ == "__main__":
    root = tk.Tk(className="fpv-receiver")  # matches StartupWMClass in the menu entry, so the dock shows the icon
    if os.path.exists(ICON):
        root.iconphoto(True, tk.PhotoImage(file=ICON))
    App(root); root.mainloop()
