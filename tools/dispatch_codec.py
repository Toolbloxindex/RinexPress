"""An opt-in sender optimization using only ordinary RXP1 receiver formats.

A caller must have independently verified the input and established receiver
compatibility. Never transmit a provisional archive. Entries are checked before
return, including fallback. A batch retains at most one (recipe, level) tuple.
The ordinary installed package, CLI, default writer set and ABI are unchanged.
"""

from dataclasses import dataclass
from time import perf_counter_ns


class RecoveryError(ValueError):
    """The ordinary decoder returned bytes other than the original."""


@dataclass(frozen=True)
class Result:
    archive: bytes
    body: bytes
    packed: bool
    recipe: str
    encoding_ns: int
    verification_ns: int
    evidence: dict


class CheckedPacker:
    """Create one instance per homogeneous source batch. No archive bytes persist."""

    def __init__(self, codec, strategy="hinted", *, gzip128=False):
        if strategy not in ("hinted", "plain3", "plain9"):
            raise ValueError("Invalid trial strategy")
        if type(gzip128) is not bool:
            raise TypeError("gzip128 must be a boolean")
        self.codec = codec
        self.strategy = strategy
        self.enabled = gzip128
        self._previous = None

    def _discover(self, source, raw, header):
        """Same installed writer tests as release encode, without the observation model."""
        c = self.codec
        kind, level = c._recipe(source, raw, header)
        if (
            kind == c.STORED
            and self.enabled
            and len(raw) > 131072
            and c._gzip(header, c._deflate128(raw), raw) == source
        ):
            return c.DICTIONARY_GZIP, 6
        return kind, level

    def pack(self, source: bytes) -> Result:
        c = self.codec
        started = perf_counter_ns()
        if not isinstance(source, bytes):
            raise TypeError("Expected bytes")
        if len(source) > c.MAX_FILE or not source.startswith(c.GZIP_MAGIC):
            raise ValueError("Expected a bounded gzip source")
        hint = self._previous
        plain = self.strategy != "hinted"
        level = {"plain3": 3, "plain9": 9}.get(self.strategy, 7)
        trace = {
            "strategy": self.strategy,
            "prior": list(hint) if hint else None,
            "zstd": level,
            "attempted": False,
            "rejected": False,
            "rejected_bytes": None,
            "reason": None,
            "predicted_size": None,
        }

        def finish(blob, selection):
            """The return path always verifies a complete ordinary release decode."""
            encoded = perf_counter_ns()
            restored = c.decode(blob)
            if restored != source:
                raise RecoveryError(
                    "Ordinary decoder returned different original bytes"
                )
            verified = perf_counter_ns()
            label = c.inspect(blob)["recipe"]
            _, kind, scale, n, *_ = c.HEAD.unpack_from(blob)
            if kind == c.DICTIONARY_GZIP and not self.enabled:
                raise RecoveryError("Writer not allowed by recipient agreement")
            if kind not in (c.STORED, c.CRX):
                self._previous = kind, scale
            mode = (
                None
                if kind == c.STORED
                else c.core.FMT.unpack_from(blob, c.HEAD.size + n)[1]
            )
            smaller = len(blob) < len(source)
            return Result(
                blob,
                blob if smaller else source,
                smaller,
                label,
                encoded - started,
                verified - encoded,
                {
                    **trace,
                    "selection": selection,
                    "mode": mode,
                    "after": list(self._previous) if self._previous else None,
                },
            )

        def stored(selection):
            return finish(c._frame(c.STORED, 0, b"", source, source), selection)

        def release(selection):
            return finish(c.encode(source, mode=129, gzip128=self.enabled), selection)

        if not plain and hint is None:
            return release("cold")
        try:
            raw = c._inflate(source)
            header = c._header(source)
        except c.ArchiveError:
            return stored("invalid_source")
        packed = c.core.pack(raw, mode=255 if plain else 129, level=level)
        trace["predicted_size"] = len(packed) + len(header) + c.HEAD.size
        # The literal controls may skip all writer work if the frame cannot win.
        # The hinted path retains the release's exact inner size criterion.
        if (plain and trace["predicted_size"] >= len(source)) or (
            not plain and len(header) + len(packed) >= len(source)
        ):
            return stored("size")
        if hint:
            trace["attempted"] = True
            candidate = c._frame(*hint, header, packed, source)
            try:
                return finish(candidate, "hint")
            except c.ArchiveError as error:
                # A failed local decode never reaches the wire. Retain the cost
                # and reason. A byte mismatch returned by decode is a hard error.
                if not str(error).startswith(
                    "Restored bytes do not match the recorded source."
                ):
                    raise
                trace.update(
                    rejected=True, rejected_bytes=len(candidate), reason=str(error)
                )
                if not plain:
                    return release("fallback")
        try:
            kind, scale = self._discover(source, raw, header)
        except c.ArchiveError:
            return stored("writer_unavailable")
        if kind == c.STORED:
            return stored("unknown")
        return finish(
            c._frame(kind, scale, header, packed, source),
            "fallback" if hint else "cold",
        )
