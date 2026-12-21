"""Parse fixed metadata fields without borrowing clock assumptions across products."""

import calendar
import re
import zlib
from datetime import UTC, datetime, timedelta

MONTHS = "Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec".upper().split()
PROGRAM = b"PGM / RUN BY / DATE"
COMPACT = b"CRINEX PROG / DATE"
LATER = re.compile(
    rb"\b(RE[- ]?PROCESS(?:ED|ING)?|RE[- ]?GENERAT(?:ED|ION)|RE[- ]?PACK(?:ED|ING)?|RE[- ]?SUBMI(?:TTED|SSION))\b"
)
HOUR = 3600


def require(condition, reason):
    if not condition:
        raise ValueError(reason)


def close_epoch(group, slot):
    instant = datetime.strptime(group + slot, "%Y%j%H%M") + timedelta(minutes=15)
    return calendar.timegm(instant.timetuple())


def single_member(blob, limit=48 << 20):
    require(blob[:3] == b"\x1f\x8b\x08", "Unknown gzip member")
    decoder = zlib.decompressobj(wbits=31)
    raw = decoder.decompress(blob, limit + 1)
    require(
        decoder.eof
        and len(raw) <= limit
        and not decoder.unused_data
        and not decoder.unconsumed_tail,
        "Truncated, multiple or oversized members",
    )
    return raw


def field(lines):
    if len(lines) != 1:
        return {"count": len(lines), "state": "missing" if not lines else "duplicate"}
    line = lines[0]
    value = line[40:60].strip().decode("ascii", "replace")
    writer = line[:20].strip().decode("ascii", "replace")
    item = {"count": 1, "program": writer, "label": value}
    regular = re.fullmatch(
        r"([0-9]{4})([0-9]{2})([0-9]{2}) ([0-9]{2})([0-9]{2})([0-9]{2})(?: ([A-Za-z0-9+-]{1,5}))?",
        value,
    )
    minute = re.fullmatch(
        r"([0-9]{1,2})-([A-Za-z]{3})-([0-9]{2}|[0-9]{4}) +([0-9]{1,2}):([0-9]{2})(?::([0-9]{2}))?(?: +([A-Za-z0-9+-]{1,5}))?",
        value,
    )
    try:
        if regular:
            nums = [int(x) for x in regular.groups()[:6]]
            zone, resolution, scheme = regular[7], 1, "standard"
        elif minute:
            year = int(minute[3])
            if len(minute[3]) == 2:
                year += 2000 if year < 80 else 1900
            nums = [
                year,
                MONTHS.index(minute[2].upper()) + 1,
                int(minute[1]),
                int(minute[4]),
                int(minute[5]),
                int(minute[6] or 0),
            ]
            zone, resolution, scheme = minute[7], (1 if minute[6] else 60), "month"
        else:
            return item | {"state": "unparsed"}
        d = datetime(*nums, tzinfo=UTC)
    except ValueError:
        return item | {"state": "invalid"}
    return item | {
        "state": "utc" if zone == "UTC" else "other_zone" if zone else "unzoned",
        "zone": zone,
        "resolution": resolution,
        "scheme": scheme,
        "nominal": int(d.timestamp()),
    }


def headers(raw, mtime):
    pgm = []
    crx = []
    traces = 0
    for line in raw.split(b"\n", 600)[:600]:
        tag = line[60:80].strip()
        if tag == b"END OF HEADER":
            break
        if tag == PROGRAM:
            pgm.append(line)
        if tag == COMPACT:
            crx.append(line)
        if tag == b"COMMENT" and LATER.search(line[:60].upper()):
            traces += 1
    else:
        raise ValueError("Missing or oversized header")
    return {
        "rnx": field(pgm),
        "crx": field(crx),
        "gzip_mtime": mtime or None,
        "reprocessing_comments": traces,
    }


def candidates(meta, close):
    result = {}
    pgm, compact = meta["rnx"], meta["crx"]
    if pgm["state"] == "utc" and pgm["scheme"] == "standard":
        result["generation"] = pgm["nominal"] - close, 1
    if compact["state"] in ("utc", "unzoned"):
        result["conversion_as_utc"] = compact["nominal"] - close, compact["resolution"]
    if meta["gzip_mtime"] is not None:
        result["mtime"] = meta["gzip_mtime"] - close, 1
    if meta.get("s3"):
        stamp = datetime.fromisoformat(meta["s3"])
        require(stamp.tzinfo == UTC and stamp.microsecond == 0, "S3 time resolution")
        result["modified"] = int(stamp.timestamp()) - close, 1
    return result
