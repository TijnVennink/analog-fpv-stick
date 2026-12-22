"""Rank raceband channels from kp_live --sweep output.

Each 'spectrum:' line has dB above the noise floor in 0.5 MHz bins.
Per channel (+-9 MHz): avg = mean level, peak = highest level seen (catches Wi-Fi bursts).
"""
import json

R = {"R1": 5658, "R2": 5695, "R3": 5732, "R4": 5769, "R5": 5806, "R6": 5843, "R7": 5880, "R8": 5917}
HALF = 9.0  # an analog channel is about 18 MHz wide


def spectra(lines):
    out = []
    for line in lines:
        i = line.find("spectrum: {")
        if i >= 0:
            try:
                out.append(json.loads(line[i + len("spectrum: "):]))
            except ValueError:
                pass
    return out


def rank(lines):
    """[(name, MHz, avg, peak)], quietest first. Empty if there was no spectrum."""
    found = spectra(lines)
    if not found:
        return []
    first, step = found[0]["first_mhz"], found[0]["bin_mhz"]
    n = max(len(s["db"]) for s in found)
    total, peak, count = [0.0] * n, [-99.0] * n, [0] * n
    for s in found:
        for k, v in enumerate(s["db"]):
            if v is None:  # bin not measured yet
                continue
            total[k] += v; count[k] += 1; peak[k] = max(peak[k], v)
    rows = []
    for name, mhz in R.items():
        bins = [k for k in range(n) if abs(first + k * step - mhz) <= HALF and count[k]]
        if bins:
            avg = sum(total[k] / count[k] for k in bins) / len(bins)
            rows.append((name, mhz, avg, max(peak[k] for k in bins)))
    return sorted(rows, key=lambda r: r[2] + 0.25 * r[3])


def report(lines):
    rows = rank(lines)
    if not rows:
        print("no spectrum lines (did the sweep run?)"); return 1
    print(f"{len(spectra(lines))} spectra. Lower is quieter. dB above noise floor.")
    print("     MHz   avg  peak")
    for name, mhz, avg, peak in rows:
        print(f"{name}  {mhz}  {avg:4.1f}  {peak:4.1f}")
    print(f"best: {rows[0][0]}")
    return 0
