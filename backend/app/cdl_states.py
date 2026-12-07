"""Per-state driver license number formats, used to pick the license number out of OCR text.

Format mini-language, segments separated by spaces:
    L  = letter, D = digit, X = letter or digit
    a count or range follows: "L1 D7" = 1 letter + 7 digits, "D7-9" = 7 to 9 digits.

These come from public references of US license number formats. They are used as hints
(the best-matching text wins), so a format that is slightly off only lowers accuracy;
it never blocks a scan. Check and extend them as you see real cards.
"""

import re
from dataclasses import dataclass


@dataclass(frozen=True)
class StateInfo:
    code: str
    name: str
    formats: tuple[str, ...]


_STATES = [
    ("AL", "Alabama", ["D7-8"]),
    ("AK", "Alaska", ["D7"]),
    ("AZ", "Arizona", ["L1 D8", "D9"]),
    ("AR", "Arkansas", ["D8-9"]),
    ("CA", "California", ["L1 D7"]),
    ("CO", "Colorado", ["D9", "L1 D3-6", "L2 D2-5"]),
    ("CT", "Connecticut", ["D9"]),
    ("DE", "Delaware", ["D1-7"]),
    ("DC", "District of Columbia", ["D7", "D9"]),
    ("FL", "Florida", ["L1 D12"]),
    ("GA", "Georgia", ["D7-9"]),
    ("HI", "Hawaii", ["L1 D8", "D9"]),
    ("ID", "Idaho", ["L2 D6 L1", "D9"]),
    ("IL", "Illinois", ["L1 D11-12"]),
    ("IN", "Indiana", ["L1 D9", "D9-10"]),
    ("IA", "Iowa", ["D9", "D3 L2 D4"]),
    ("KS", "Kansas", ["L1 D8", "D9"]),
    ("KY", "Kentucky", ["L1 D8-9", "D9"]),
    ("LA", "Louisiana", ["D8-9"]),
    ("ME", "Maine", ["D7", "D7 L1", "D8"]),
    ("MD", "Maryland", ["L1 D12"]),
    ("MA", "Massachusetts", ["L1 D8", "D9"]),
    ("MI", "Michigan", ["L1 D10", "L1 D12"]),
    ("MN", "Minnesota", ["L1 D12"]),
    ("MS", "Mississippi", ["D9"]),
    ("MO", "Missouri", ["L1 D5-9", "D9", "D9 L1", "D8 L2"]),
    ("MT", "Montana", ["L1 D8", "D9", "D13"]),
    ("NE", "Nebraska", ["L1 D6-8"]),
    ("NV", "Nevada", ["D9-10", "D12", "L1 D8"]),
    ("NH", "New Hampshire", ["D2 L3 D5"]),
    ("NJ", "New Jersey", ["L1 D14"]),
    ("NM", "New Mexico", ["D8-9"]),
    ("NY", "New York", ["D9", "L1 D7", "L1 D18", "D8", "D16", "L8"]),
    ("NC", "North Carolina", ["D1-12"]),
    ("ND", "North Dakota", ["L3 D6", "D9"]),
    ("OH", "Ohio", ["L2 D6", "D8"]),
    ("OK", "Oklahoma", ["L1 D9", "D9"]),
    ("OR", "Oregon", ["D1-9", "L1 D6"]),
    ("PA", "Pennsylvania", ["D8"]),
    ("RI", "Rhode Island", ["D7", "L1 D6"]),
    ("SC", "South Carolina", ["D5-11"]),
    ("SD", "South Dakota", ["D6-10", "D12"]),
    ("TN", "Tennessee", ["D7-9"]),
    ("TX", "Texas", ["D7-8"]),
    ("UT", "Utah", ["D4-10"]),
    ("VT", "Vermont", ["D8", "D7 L1"]),
    ("VA", "Virginia", ["L1 D8-11", "D9"]),
    ("WA", "Washington", ["L3 X9", "X12"]),  # newer "WDL" + 9 characters; older 12 name-based characters
    ("WV", "West Virginia", ["D7", "L1-2 D5-6"]),
    ("WI", "Wisconsin", ["L1 D13"]),
    ("WY", "Wyoming", ["D9-10"]),
]

STATES: dict[str, StateInfo] = {code: StateInfo(code, name, tuple(f)) for code, name, f in _STATES}
STATE_NAMES = {info.name.upper(): code for code, info in STATES.items()}

# Characters OCR commonly confuses. Used to repair a value to fit the expected format.
_TO_DIGIT = {"O": "0", "Q": "0", "D": "0", "U": "0", "I": "1", "L": "1", "T": "1", "J": "1",
             "Z": "2", "S": "5", "B": "8", "G": "6", "A": "4"}
_TO_LETTER = {"0": "O", "1": "I", "2": "Z", "4": "A", "5": "S", "6": "G", "8": "B"}


def _parse_format(spec: str) -> list[tuple[str, int, int]]:
    segments = []
    for part in spec.split():
        kind, rng = part[0], part[1:]
        lo, _, hi = rng.partition("-")
        segments.append((kind, int(lo), int(hi or lo)))
    return segments


_PARSED = {code: [_parse_format(f) for f in info.formats] for code, info in STATES.items()}


def _fit(value: str, segments: list[tuple[str, int, int]]) -> tuple[str, int] | None:
    """Fit `value` to the format, repairing confused characters.

    Returns (repaired value, number of repairs) for the fit with the fewest repairs, or None.
    """
    best: tuple[str, int] | None = None

    def walk(i: int, seg: int, out: str, fixes: int) -> None:
        nonlocal best
        if best is not None and fixes >= best[1]:
            return
        if seg == len(segments):
            if i == len(value):
                best = (out, fixes)
            return
        kind, lo, hi = segments[seg]
        chunk, chunk_fixes = "", 0
        for n in range(1, hi + 1):
            if i + n > len(value):
                break
            ch = value[i + n - 1]
            if kind == "D" and not ch.isdigit():
                if ch not in _TO_DIGIT:
                    break
                ch, chunk_fixes = _TO_DIGIT[ch], chunk_fixes + 1
            elif kind == "L" and not ch.isalpha():
                if ch not in _TO_LETTER:
                    break
                ch, chunk_fixes = _TO_LETTER[ch], chunk_fixes + 1
            chunk += ch
            if n >= lo:
                walk(i + n, seg + 1, out + chunk, fixes + chunk_fixes)

    walk(0, 0, "", 0)
    return best


def match_license_number(raw: str, state: str | None) -> tuple[str, int] | None:
    """Try to read `raw` as a license number for `state`. Returns (number, repairs) or None."""
    value = re.sub(r"[^A-Z0-9]", "", raw.upper())
    if len(value) < 4:
        return None
    if state not in _PARSED:
        # Unknown state: accept 5-16 characters with at least 4 digits, no repairs possible.
        if 5 <= len(value) <= 16 and sum(c.isdigit() for c in value) >= 4:
            return value, 0
        return None
    fits = [f for f in (_fit(value, segs) for segs in _PARSED[state]) if f]
    return min(fits, key=lambda f: f[1]) if fits else None
