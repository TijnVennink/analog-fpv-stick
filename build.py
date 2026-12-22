#!/usr/bin/env python3
"""Builds kp_live, kp_sim, kp_gen and usb3 into build/bin/. Linux, Windows (MSYS2), macOS.

Extra arguments go to cmake. --save-fw: update src/fw from a real mipsel assembler.
"""
import hashlib
import os
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
FPV = ROOT / "fpvDROID"
WSDR = FPV / "third_party" / "wifi-sdr"
BUILD = ROOT / "build"
FW = ROOT / "src" / "fw"  # assembled on-chip programs, for systems without the assembler
TARGETS = ["kp_live", "kp_sim", "kp_gen", "usb3"]


def run(*cmd):
    print("+", *cmd, flush=True)
    subprocess.run([str(c) for c in cmd], check=True)


def submodules():
    """Fetches what is needed (--recursive would also fetch large vendor drivers)."""
    for repo, path, probe in [(ROOT, "fpvDROID", FPV / "native"),
                              (FPV, "third_party/wifi-sdr", WSDR / "src"),
                              (WSDR, "external/devourer", WSDR / "external/devourer/src")]:
        if not probe.exists():
            run("git", "-c", "core.autocrlf=false", "-C", repo, "submodule", "update", "--init", path)


def apply_patches():
    for prefix, repo in [("fpvdroid-", FPV), ("wifi-sdr-", WSDR)]:
        for patch in sorted((ROOT / "patches").glob(prefix + "*.patch")):
            git = ["git", "-C", str(repo), "apply"]
            # reverses cleanly = already applied
            if subprocess.run(git + ["--reverse", "--check", str(patch)], capture_output=True).returncode:
                run(*git, patch)


def compiler():
    """cmake options: on Linux the first compiler that is new enough (GCC 11 is not)."""
    if not sys.platform.startswith("linux") or "CXX" in os.environ:
        return []
    for cc, cxx, oldest in [("gcc-14", "g++-14", 14), ("gcc-13", "g++-13", 13), ("gcc-12", "g++-12", 12),
                            ("gcc", "g++", 12), ("clang", "clang++", 14)]:
        if shutil.which(cc) and shutil.which(cxx):
            version = subprocess.check_output([cxx, "-dumpversion"], text=True)
            if int(version.split(".")[0]) >= oldest:
                return [f"-DCMAKE_C_COMPILER={cc}", f"-DCMAKE_CXX_COMPILER={cxx}"]
    sys.exit("build.py: need g++ 12 or newer (Ubuntu 22.04: sudo apt install g++-12)")


def fw_hash():
    h = hashlib.sha256()
    for src in sorted((WSDR / "src" / "fw").glob("*.S")):
        h.update(src.name.encode() + src.read_bytes().replace(b"\r", b""))
    return h.hexdigest()


def assembler():
    """cmake options: without mipsel binutils, src/nomips.py hands out the files in src/fw."""
    if shutil.which("mipsel-linux-gnu-as") and shutil.which("xxd"):
        return []
    if (FW / "sources.sha256").read_text().strip() != fw_hash():
        sys.exit("build.py: src/fw is out of date: run `python3 build.py --save-fw` with mipsel binutils")
    stub = f"{Path(sys.executable).as_posix()};{(ROOT / 'src' / 'nomips.py').as_posix()}"
    return [f"-D{tool}:STRING={stub}" for tool in ("MIPS_AS", "MIPS_LD", "MIPS_OBJCOPY", "XXD")]


def save_fw():
    if not shutil.which("mipsel-linux-gnu-as"):
        sys.exit("build.py: --save-fw needs mipsel-linux-gnu-as")
    FW.mkdir(exist_ok=True)
    for old in FW.glob("*.h"):
        old.unlink()
    for header in BUILD.glob("fpvdroid/wifi-sdr/fw/*.h"):
        (FW / header.name).write_bytes(header.read_bytes())
    (FW / "sources.sha256").write_bytes((fw_hash() + "\n").encode())


def main():
    args = sys.argv[1:]
    save = "--save-fw" in args
    args = [a for a in args if a != "--save-fw"]
    submodules()
    apply_patches()
    generator = ["-G", "Ninja"] if shutil.which("ninja") and not (BUILD / "CMakeCache.txt").exists() else []
    run("cmake", "-S", ROOT / "src", "-B", BUILD, "-DCMAKE_BUILD_TYPE=Release",
        *generator, *compiler(), *assembler(), *args)
    run("cmake", "--build", BUILD, "--parallel", str(os.cpu_count()), "--target", *TARGETS)
    if os.name == "nt":  # DLLs next to the programs, so they start outside the MSYS2 shell
        tools = Path(shutil.which(os.environ.get("CXX", "g++"))).parent
        for name in ["libusb-1.0", "libstdc++-6", "libgcc_s_seh-1", "libwinpthread-1"]:
            if (tools / f"{name}.dll").exists():
                shutil.copy(tools / f"{name}.dll", BUILD / "bin")
    if save:
        save_fw()
    print("done:", BUILD / "bin")


if __name__ == "__main__":
    main()
