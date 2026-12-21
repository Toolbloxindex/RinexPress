"""Plot measured paired transfer times without a graphics dependency."""

from pathlib import Path
from statistics import mean
import argparse

HOME = Path(__file__).resolve().parents[1]
OUT = HOME / "docs" / "flight.svg"


def draw():
    groups = {1: [], 5: [], 20: []}
    for l in (HOME / "studies/flow/README.md").read_text(encoding="utf-8").splitlines():
        if l.startswith("| France |"):
            parts = [s.strip() for s in l.split("|")[1:-1]]
            if len(parts) == 7 and parts[1] in ("1", "5", "20"):
                groups[int(parts[1])].append((float(parts[3]), float(parts[5])))
    assert [len(g) for g in groups.values()] == [2, 2, 1]
    fig = [
        """<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1100 382" width="1100" height="382" role="img" aria-labelledby="title description">
<title id="title">Elapsed time to deliver and verify 16 French observation files</title>
<desc id="description">At 1 megabit per second the pipelined archive takes 39.77 seconds and direct transfer takes 85.57. At 5 the archive takes 13.29 and direct takes 17.15. At 20 direct wins, 4.33 seconds to 13.20. Each pair uses a separate scale.</desc>
<rect width="1100" height="382" rx="20" fill="#0c282d"/>
<g font-family="DejaVu Sans, Arial, sans-serif" fill="#f3f7ef">
<g transform="translate(36 32)" fill="none" stroke="#baf58e" stroke-width="4" stroke-linecap="round"><path d="M0 10h6M13 4v12M21 0v20M29 5v10M36 8h6"/></g>
<text x="91" y="49" font-weight="700" font-size="21">RinexPress</text>
<text x="1065" y="47" text-anchor="end" font-size="15" fill="#aed1c9" letter-spacing="1.5">16 FILES   /   FRANCE   /   PACED TCP</text>
<path d="M35 74H1065" stroke="#426065"/>"""
    ]
    for i, (speed, trials) in enumerate(groups.items()):
        direct, codec = [mean(a) for a in zip(*trials)]
        gain = (1 - codec / direct) * 100
        x = 36 + i * 354
        tag = f"{gain:.1f}% less time" if gain > 0 else f"{codec / direct:.2f}× as long"
        accent = "#baf58e" if gain > 0 else "#ffae7e"
        fig.append(f'<g transform="translate({x} 0)">')
        fig.append(
            f'<text y="135" font-size="38" font-weight="700">{speed} <tspan font-weight="400" font-size="22" fill="#bad3cd">Mb/s</tspan></text>'
        )
        for k, (label, v, fill) in enumerate(
            [("Direct", direct, "#a8c3c4"), ("RinexPress", codec, "#baf58e")]
        ):
            row = 178 + k * 61
            length = 298 * v / max(direct, codec)
            fig.append(
                f'<text y="{row}" font-size="17">{label}</text><text x="298" y="{row}" text-anchor="end" font-size="17" font-weight="600">{v:.2f} s</text>'
            )
            fig.append(
                f'<rect y="{row + 11}" width="298" height="13" rx="4" fill="#234549"/><rect y="{row + 11}" width="{length:.3f}" height="13" rx="4" fill="{fill}"/>'
            )
        fig.append(
            f'<text y="304" font-size="21" font-weight="600" fill="{accent}">{tag}</text></g>'
        )
    fig.append("""<path d="M35 328H1065" stroke="#426065"/>
<text x="36" y="360" fill="#bad3cd" font-size="15">Seconds to verify the batch on loopback with software installed. Each pair has its own scale.</text>
</g></svg>""")
    return ("\n".join(fig) + "\n").encode()


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--check", action="store_true")
    args = cli.parse_args()
    buf = draw()
    if args.check:
        if buf != OUT.read_bytes():
            raise SystemExit("Chart does not match the paired timing table")
    else:
        OUT.write_bytes(buf)
    print("Verified", OUT.name)
