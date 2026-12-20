"""Deterministic artificial Compact RINEX exercise, no real site coordinates."""

import math
import random


def synthetic(epochs=240, satellites=4, seed=135):
    if not 1 <= epochs <= 2880 or not 1 <= satellites <= 30:
        raise ValueError("fixture size")
    rng = random.Random(seed)

    def line(body, label):
        return f"{body:60}{label}\n".encode()

    records = [
        line("     3.0            COMPACT RINEX FORMAT", "CRINEX VERS   / TYPE"),
        line("RINEXPRESS TEST", "CRINEX PROG / DATE"),
        line("     3.05           OBSERVATION DATA    M", "RINEX VERSION / TYPE"),
        line("ARTIFICIAL DATA FOR CODEC TESTS ONLY", "COMMENT"),
        line("G    8 C1C L1C D1C S1C C2W L2W D2W S2W", "SYS / # / OBS TYPES"),
        line("    30.000", "INTERVAL"),
        line("", "END OF HEADER"),
    ]
    last = [[[], [], []] for _ in range(satellites)]
    previous = ""
    for step in range(epochs):
        sec = step * 30
        epoch = f"> 2026 01 04 {sec // 3600:02} {(sec // 60) % 60:02} {sec % 60:2}.0000000  0{satellites:3}      "
        epoch += "".join(f"G{k + 1:02}" for k in range(satellites))
        text = (
            epoch
            if not previous
            else "".join(
                " " if c == a else "&" if c == " " else c
                for a, c in zip(previous, epoch)
            ).rstrip()
        )
        records.append((text + "\n\n").encode())
        previous = epoch
        clock = rng.gauss(0, 0.15)
        for k in range(satellites):
            w = 2 * math.pi / 43082
            a = w * sec + 2 * math.pi * (k + 0.3) / satellites
            r = 23750000 + 2000000 * math.cos(a) + clock
            v = -2000000 * w * math.sin(a)
            obs = []
            for band in [1575420000, 1227600000]:
                wavelength = 299792458 / band
                obs.extend(
                    [
                        round((r + rng.gauss(0, 0.35)) * 1000),
                        round((r / wavelength + rng.gauss(0, 0.009)) * 1000),
                        round((-v / wavelength + rng.gauss(0, 0.011)) * 1000),
                        round((41500 + 4500 * math.cos(a) + rng.gauss(0, 600)) / 50)
                        * 50,
                    ]
                )
            vec = obs
            for i in range(3):
                old = last[k][i]
                last[k][i] = vec
                if not old:
                    break
                vec = [x - y for x, y in zip(vec, old)]
            prefix = "3&" if step == 0 else ""
            codes = " ".join(prefix + str(z) for z in vec)
            records.append(
                (codes + (" &&&&&&&&&&&&&&&&" if not step else "") + "\n").encode()
            )
    return b"".join(records)


if __name__ == "__main__":
    import sys

    sys.stdout.buffer.write(synthetic())
