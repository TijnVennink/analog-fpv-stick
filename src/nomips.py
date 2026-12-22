"""Stands in for mipsel as / ld / objcopy / xxd: copies the prebuilt header from src/fw."""
import shutil
import sys
from pathlib import Path

args = sys.argv[1:]
if "-i" in args:  # xxd -i name.bin name.h
    shutil.copy(Path(__file__).parent / "fw" / args[-1], args[-1])
else:  # as / ld: the output follows -o; objcopy: it is the last argument
    Path(args[args.index("-o") + 1] if "-o" in args else args[-1]).touch()
