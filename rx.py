#!/usr/bin/env python3
"""Analog FPV receiver with an RTL8812BU stick.

  rx.py check             is the adapter there, on USB 3, free of the Linux driver? (Linux)
  rx.py usb3              switch the adapter to USB 3 (needed after every plug-in)
  rx.py test [40|20]      10 s stream test
  rx.py sweep             5.8 GHz spectrum, once a second
  rx.py channels [SEC]    rank R1-R8 by noise (transmitters off), default 30 s
  rx.py watch MHZ [pal]   video in a window (extra kp_live options go after)
  rx.py scan [pal]        find a transmitter and show it
  rx.py rec on|off        start/stop recording a running watch to recordings/

Without the adapter: SIM=recording.cs16 rx.py watch 5769
"""
import datetime, glob, os, queue, signal, subprocess, sys, threading

import rank

HERE = os.path.dirname(os.path.abspath(__file__))
BIN = os.path.join(HERE, "build", "bin")
RECDIR = os.path.join(HERE, "recordings")
REC_FLAG = os.path.join(RECDIR, ".on")  # record while this file exists
EXE = ".exe" if os.name == "nt" else ""
IDS = os.environ.get("ID", "2357:0115 2357:012d 2357:0138 0bda:b812").split()
MODES = {False: (720, 484, 60), True: (720, 576, 50)}  # pal -> width, height, fps


def tool(name):
    path = os.path.join(BIN, name + EXE)
    if not os.path.exists(path):
        sys.exit(f"{path} is missing: run 'python3 build.py' first")
    return path


def radio():
    """Command (and environment) for kp_live, or kp_sim playing the recording in $SIM."""
    sim = os.environ.get("SIM")
    if not sim:
        return [tool("kp_live")], None
    return [tool("kp_sim")], dict(os.environ, KP_SIM_FILE=sim)


def find_adapter(root="/sys/bus/usb/devices"):
    """sysfs folder of the first known adapter, or None (Linux)."""
    def read(d, name):
        try:
            with open(os.path.join(d, name)) as f:
                return f.read().strip()
        except OSError:
            return ""
    for d in sorted(glob.glob(os.path.join(root, "*"))):
        if f"{read(d, 'idVendor')}:{read(d, 'idProduct')}" in IDS:
            return d
    return None


def check():
    if not sys.platform.startswith("linux"):
        print("check: only on Linux; plug in the adapter and run 'rx.py usb3'"); return 0
    d = find_adapter()
    if not d:
        print(f"no adapter found ({' '.join(IDS)}); plugged in?"); return 1
    with open(os.path.join(d, "speed")) as f:
        speed = int(f.read())
    usb3 = "(USB 3)" if speed >= 5000 else "(USB 2: run 'rx.py usb3')"
    print(f"adapter: {os.path.basename(d)}, speed {speed} Mb/s {usb3}")
    bound = glob.glob(os.path.join(d, "*:*", "driver"))
    print("linux driver: " + ("LOADED (switch the stick to FPV mode)" if bound else "off"))
    with open(os.path.join(d, "busnum")) as b, open(os.path.join(d, "devnum")) as n:
        node = f"/dev/bus/usb/{int(b.read()):03}/{int(n.read()):03}"
    print("access: " + ("ok" if os.access(node, os.W_OK) else "NO (install the udev rule, see README)"))
    return 0


class Recorder:
    """Frames -> mp4 with ffmpeg. If the encoder falls behind, only the recording drops frames."""
    def __init__(self, width, height, fps):
        os.makedirs(RECDIR, exist_ok=True)
        self.path = os.path.join(RECDIR, datetime.datetime.now().strftime("fpv-%Y%m%d-%H%M%S.mp4"))
        # own process group: a Ctrl-C on the watch must not kill ffmpeg before it closes the file
        own = {"creationflags": subprocess.CREATE_NEW_PROCESS_GROUP} if os.name == "nt" else \
              {"start_new_session": True}
        self.ff = subprocess.Popen(
            ["ffmpeg", "-loglevel", "error", "-f", "rawvideo", "-pixel_format", "rgb0",
             "-video_size", f"{width}x{height}", "-framerate", str(fps), "-i", "-", "-vf", "setdar=4/3",
             "-c:v", "libx264", "-preset", "superfast", "-crf", "23", "-pix_fmt", "yuv420p", self.path],
            stdin=subprocess.PIPE, **own)
        self.q, self.frames, self.dropped = queue.Queue(maxsize=30), 0, 0
        self.thread = threading.Thread(target=self._write, daemon=True); self.thread.start()
        print(f"rec: started {self.path}", file=sys.stderr, flush=True)

    def _write(self):
        while (frame := self.q.get()) is not None:
            try:
                self.ff.stdin.write(frame)
            except OSError:
                return

    def add(self, frame):
        try:
            self.q.put_nowait(bytes(frame)); self.frames += 1
        except queue.Full:
            self.dropped += 1

    def close(self):
        self.q.put(None); self.thread.join()
        try:
            self.ff.stdin.close()
        except OSError:
            pass
        self.ff.wait()
        print(f"rec: saved {self.path} ({self.frames} frames, {self.dropped} dropped)", file=sys.stderr, flush=True)


def pump(src, dst, width, height, fps, recorder=Recorder):
    """Copy whole frames from src to dst, recording them while REC_FLAG exists."""
    frame = bytearray(width * height * 4)
    rec = None
    try:
        while True:
            n, view = 0, memoryview(frame)
            while n < len(frame):
                got = src.readinto(view[n:])
                if not got:
                    return
                n += got
            dst.write(frame); dst.flush()
            on = os.path.exists(REC_FLAG)
            if on and not rec:
                rec = recorder(width, height, fps)
            elif rec and not on:
                rec.close(); rec = None
            if rec:
                rec.add(frame)
    finally:
        if rec:
            rec.close()


def stop(proc):
    if proc.poll() is None:
        proc.terminate() if os.name == "nt" else proc.send_signal(signal.SIGINT)
    try:
        proc.wait(timeout=10)
    except subprocess.TimeoutExpired:
        proc.kill()


def show(args, pal):
    """Run the radio with --frames and show them in ffplay at 4:3."""
    width, height, fps = MODES[pal]
    cmd, env = radio()
    if os.path.exists(REC_FLAG):
        os.remove(REC_FLAG)  # left over from an earlier watch
    kp = subprocess.Popen(cmd + args + ["--frames"], stdout=subprocess.PIPE, env=env)
    play = subprocess.Popen(
        ["ffplay", "-loglevel", "error", "-f", "rawvideo", "-pixel_format", "rgb0",
         "-video_size", f"{width}x{height}", "-framerate", str(fps), "-vf", "setdar=4/3",
         "-fflags", "nobuffer", "-window_title", "FPV " + " ".join(args), "-i", "-"],
        stdin=subprocess.PIPE)
    try:
        pump(kp.stdout, play.stdin, width, height, fps)
    except (KeyboardInterrupt, BrokenPipeError, OSError):
        pass  # Ctrl-C, or the video window was closed
    finally:
        kp.stdout.close()  # or kp blocks writing frames nobody reads, and cannot exit cleanly
        stop(kp)
        try:
            play.stdin.close()
        except OSError:
            pass
        stop(play)
        if os.path.exists(REC_FLAG):
            os.remove(REC_FLAG)
    return 0


def channels(seconds):
    cmd, env = radio()
    kp = subprocess.Popen(cmd + ["--sweep", "5635", "5955"], stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                          text=True, errors="replace", env=env)
    timer = threading.Timer(seconds, stop, [kp]); timer.start()
    lines = list(kp.stdout)
    timer.cancel()
    return rank.report(lines)


def run(args):
    cmd, env = radio()
    try:
        return subprocess.call(cmd + args, env=env)
    except KeyboardInterrupt:
        return 0


def main(argv):
    command, args = (argv[0], argv[1:]) if argv else ("check", [])
    if command == "check":
        return check()
    if command == "usb3":
        return subprocess.call([tool("usb3")])
    if command == "test":
        return run(["--test", "2" if args[:1] == ["20"] else "1", "10"])
    if command == "sweep":
        return run(["--sweep", "5635", "5955"])
    if command == "channels":
        return channels(float(args[0]) if args else 30)
    if command in ("watch", "scan"):
        if command == "watch" and not args:
            print("usage: rx.py watch MHZ [pal]"); return 2
        mhz = [args.pop(0)] if command == "watch" else []
        pal = args[:1] == ["pal"]
        return show(["--" + command] + mhz + args[1 if pal else 0:], pal)
    if command == "rec" and args in (["on"], ["off"]):
        if args == ["on"]:
            os.makedirs(RECDIR, exist_ok=True); open(REC_FLAG, "w").close()
        elif os.path.exists(REC_FLAG):
            os.remove(REC_FLAG)
        return 0
    print(__doc__); return 2


if __name__ == "__main__":
    if os.name == "nt":
        signal.signal(signal.SIGBREAK, signal.default_int_handler)
    sys.exit(main(sys.argv[1:]))
