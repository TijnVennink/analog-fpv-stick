# analog-fpv-stick

<img src="icon/analog-fpv-stick.png" alt="A USB stick receiving video from a whoop" width="160">

**A very simple interface for watching 5.8 GHz analog FPV video on a laptop.** A cheap RTL8812BU USB Wi-Fi stick
is used as a software radio. The radio and decoder are [fpvDROID](https://github.com/Auburn/fpvDROID)'s; this is
a small front end that makes them easy to use:

- **Live video** in a window, NTSC or PAL, with little buffering (latency has not been measured on a laptop).
- **Record to mp4** with one button.
- **Channel ranking:** listens for 30 s and picks the quietest raceband channel.
- **Scan** to find a transmitter.
- **Remembers** your channel and picture options.
- **One button** to use the stick as a normal Wi-Fi adapter again (Linux).
- **Tests** that run without the stick.

## Status

This is a quick project, coded with an AI agent ([Claude Code](https://claude.com/claude-code)).

- Works well on this system: Ubuntu 22.04, TP-Link Archer T3U, a Meteor75 Pro whoop.
  Tried at 25 mW and 100 mW; range has not been measured.
- Other RTL8812BU sticks should work. Your mileage may vary with other hardware.
- **Tested with a stick on Linux only, not yet on Windows or macOS.** macOS builds and passes the tests on GitHub;
  Windows has only been cross-compiled.
- On Windows or a Mac? Please try it, fix whatever needs fixing and open a pull request. A report of what happened
  helps too.

Want to help? Please do: see [CONTRIBUTING.md](CONTRIBUTING.md). Make a branch for each separate feature and open a
pull request.

## What you need

- A USB Wi-Fi stick with the **RTL8812BU** chip, one of these USB IDs:
  `2357:012d` (Archer T3U), `2357:0138` (T3U Plus), `2357:0115` (T4U **v3**) or `0bda:b812` (generic).
  RTL8812AU sticks do not work.
- A **USB 3** port, and a USB 3 cable if you use one. On USB 2 there is no video.
- A 5.8 GHz analog video transmitter.

## Quick start

### 1. Install the dependencies

**Ubuntu 22.04 or Debian 12** (Debian tested in a container, not on an installed system)

```sh
sudo apt install python3 python3-tk git g++-12 cmake ninja-build pkg-config libusb-1.0-0-dev ffmpeg
```

**Windows** (untested with a stick): install [MSYS2](https://www.msys2.org), then in its **UCRT64** shell:

```sh
pacman -S git mingw-w64-ucrt-x86_64-{gcc,cmake,ninja,pkgconf,libusb,python,tk,ffmpeg}
```

**macOS** (builds on GitHub, untested with a stick): install the Xcode Command Line Tools and
[Homebrew](https://brew.sh), then

```sh
brew install cmake ninja pkg-config libusb python-tk ffmpeg
```

### 2. Get and build

```sh
git clone https://github.com/TijnVennink/analog-fpv-stick.git
cd analog-fpv-stick
python3 build.py
```

`build.py` fetches the submodules it needs, applies the patches and puts the programs in `build/bin/`. There is
no need for `git clone --recursive`, which also downloads large driver sources that the build does not use.

### 3. Set up the stick

**Linux**, once:

```sh
sudo cp fpvDROID/third_party/wifi-sdr/tools/70-wsdr.rules /etc/udev/rules.d/
sudo udevadm control --reload
sudo tools/stick_mode.sh fpv    # keeps Linux's Wi-Fi driver off the stick
```

Then plug the stick in (or unplug it and plug it back).

`fpv` mode stays on after a reboot. It blocks the Linux drivers `rtw88_8822bu`, `rtw88_8822cu`, `rtw88_8821cu`,
`88x2cu` and `mt76x2u`, so other adapters that use them stop working as Wi-Fi too. Undo it with:

```sh
sudo tools/stick_mode.sh wifi
```

**Windows** (untested): the stick needs the generic WinUSB driver, which you can set with
[Zadig](https://zadig.akeo.ie/) (Options, List All Devices, pick the stick, WinUSB, Replace Driver). It then no
longer works as a Wi-Fi card until you restore its old driver in Device Manager.

**macOS** (untested): no setup steps are known.

### 4. Watch

Plug in the stick, then start the window from the `analog-fpv-stick` folder:

| System | Start with |
|---|---|
| Linux | `./rx_ui.py` |
| Windows (MSYS2 UCRT64 shell) | `python rx_ui.py` |
| macOS | `python3 rx_ui.py` |

In the window, press **Switch to USB 3** after every plug-in, pick your channel and press **Watch**.

On Linux, `tools/install_menu.sh` adds "FPV Receiver" to the applications menu. The Wi-Fi and mode buttons only
exist on Linux.

## Command line

On Windows, write `python rx.py` instead of `./rx.py`.

```sh
./rx.py check               # adapter found? USB 3? driver off? access? (Linux)
./rx.py usb3                # switch the stick to USB 3, needed after every plug-in
./rx.py test                # 10 s stream test at 40 MS/s ("test 20" for 20 MS/s)
./rx.py watch 5769          # watch a frequency in MHz (NTSC)
./rx.py watch 5769 pal      # PAL camera
./rx.py scan                # find a transmitter and show it
./rx.py sweep               # 5.8 GHz spectrum, once a second, Ctrl-C to stop
./rx.py channels 30         # rank R1-R8 by noise, transmitters off
./rx.py rec on              # record a running watch to recordings/ ("rec off" to stop)
```

Extra options go after `watch`, for example `./rx.py watch 5769 --diversity --hold-torn`. Others are
`--offset-tune`, `--comb`, `--smooth` and `--msps 20`. Only one program can use the stick at a time.

Without a stick, a recording can stand in for it: `SIM=recording.cs16 ./rx.py watch 5769`
(see [CONTRIBUTING.md](CONTRIBUTING.md) to make one).

## Troubleshooting

**No video, stick on USB 2.** After plugging in, run `./rx.py usb3`. If it says it "already tried, still USB 2"
(`already_tried`), the cable, hub or port has no USB 3 wires. Use a USB 3 one (usually blue, marked SS), replug
and try again. Plugging straight into the laptop is best.

**No signal.** Check the frequency the VTX really transmits on. The channel name shown in Betaflight can differ
from it if the VTX table does not match the VTX: look at "Current Values > Frequency" in the VTX tab. `scan` can
miss a weak signal, so also try `watch` with the frequency. A VTX powered only by USB gets hot fast, so keep
tests short or use a fan.

**Mouse or other 2.4 GHz devices are slow.** USB 3 traffic makes radio noise at 2.4 GHz that disturbs nearby
dongles. Move the dongle or the stick away with an extension cable, or use Bluetooth.

**Windows: no video or many drops.** The stock USB library is expected to be too slow for 40 MS/s there.
Use the "20 MS/s" box, or `--msps 20`.

**macOS: "already tried" with a USB 3 cable.** The chip can report this wrongly after power-up. Replug and try
again.

**Adapter cannot be opened (Linux).** Run `./rx.py check`, install the udev rule, make sure the stick is in
`fpv` mode, and replug.

## Built on / thanks

This project is mostly other people's work. Thank you all.

We use [**fpvDROID**](https://github.com/Auburn/fpvDROID) by Auburn as a dependency (a git submodule) for the
radio code and the video decoder. This repository is not a GitHub fork of it. fpvDROID in turn builds on:

- [kepyur](https://github.com/gilankpam/kepyur) by gilankpam, the app fpvDROID was forked from.
- [wifi-sdr](https://github.com/snokvist/wifi-sdr) by snokvist, which gets raw radio samples out of the chip.
- [devourer](https://github.com/OpenIPC/devourer) by OpenIPC, the userspace driver for the chip.
- [Play RX](https://github.com/scerstt/PlayRX) by scerstt, the source of several picture and USB improvements.
- [FPVDesktopWiFiReceiver](https://github.com/Pwn3dP4nd4/FPVDesktopWiFiReceiver) by Pwn3dP4nd4, the source of
  its digital signal detector.

Also [libusb](https://libusb.info) for USB access and [FFmpeg](https://ffmpeg.org) for the window and recording.

## License

No rights reserved, as far as we can give that:

- Our own code (the Python and shell scripts, `tools/`, `tests/`, `icon/` and the docs) is public domain under
  [The Unlicense](LICENSE).
- `src/` and `patches/` link to or change GPL code, so they are **GPL-2.0**, like fpvDROID. The same goes for the
  built programs. See [COPYING.GPL-2.0](COPYING.GPL-2.0).
- The submodules keep their own licenses.

## Use at your own risk

There is no warranty of any kind. This tool only receives. It does not flash the stick: the code it loads goes
into the chip's RAM and is gone after unplugging. Follow your local radio laws; that is your responsibility.
