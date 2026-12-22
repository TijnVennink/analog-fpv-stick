# Contributing

Help is welcome, and it can be small.

## Changes

1. Fork the repository.
2. Make a branch for each separate feature or fix, and keep it small.
3. Run the tests: `python3 -m unittest discover tests`
4. Open one pull request per branch. Say what you changed and how you tried it.

No adapter is needed for the tests. Run `python3 build.py` first, or the end-to-end tests are skipped.

To try the receiver without a stick, make a fake transmitter recording and play it:

```sh
build/bin/kp_gen build/test --frames 30 --cnr 35   # writes build/test.cs16
SIM=build/test.cs16 ./rx.py watch 5769
```

`src/fw/` holds the on-chip programs, prebuilt for systems without the MIPS assembler. If the wifi-sdr sources
they come from change, update them with `python3 build.py --save-fw` on a system with `binutils-mipsel-linux-gnu`.

Changes to the radio code or decoder itself may belong upstream, in
[fpvDROID](https://github.com/Auburn/fpvDROID) or [wifi-sdr](https://github.com/snokvist/wifi-sdr).

## Reports

Reports about other sticks, other Linux versions, Windows and macOS are very welcome, also "it works". Please
include:

- the stick and its USB ID,
- the operating system and the computer,
- the output of `python3 rx.py test`.

Check logs before posting them, and remove anything personal.

## AI-assisted contributions

Fine, if you have tested them. Say so in the commit message.

## License

Contributions are under the same license as the files they touch: The Unlicense for our own code and docs,
GPL-2.0 for `src/` and `patches/`. New files follow the folder they are in.
