"""Numbers in speech: integers to words for the voice, and spoken number words back to digits.

Speech-to-text may write "four seven two nine", "forty seven ninety two" or "4729" for the same
reference, so grounding compares every reading the transcript allows.
"""

import re

_ONES = [
    "zero",
    "one",
    "two",
    "three",
    "four",
    "five",
    "six",
    "seven",
    "eight",
    "nine",
    "ten",
    "eleven",
    "twelve",
    "thirteen",
    "fourteen",
    "fifteen",
    "sixteen",
    "seventeen",
    "eighteen",
    "nineteen",
]
_TENS = ("", "", "twenty", "thirty", "forty", "fifty", "sixty", "seventy", "eighty", "ninety")
_SCALES = ((1_000_000_000, "billion"), (1_000_000, "million"), (1_000, "thousand"))
_ORDINAL_SUFFIX = {
    "one": "first",
    "two": "second",
    "three": "third",
    "five": "fifth",
    "eight": "eighth",
    "nine": "ninth",
    "twelve": "twelfth",
}

_WORD_VALUES: dict[str, int] = {word: i for i, word in enumerate(_ONES)}
_WORD_VALUES.update({word: i * 10 for i, word in enumerate(_TENS) if word})
_WORD_VALUES["oh"] = 0  # "four oh seven"

_DIGIT_RUN = re.compile(r"\d+(?:[ -]\d+)*")
_TOKEN = re.compile(r"[a-z]+|\d+")


def cardinal(n: int) -> str:
    """42 -> "forty-two". US English, without "and"."""
    if n < 0:
        return "minus " + cardinal(-n)
    if n < 20:
        return _ONES[n]
    if n < 100:
        tens, ones = divmod(n, 10)
        return _TENS[tens] + (f"-{_ONES[ones]}" if ones else "")
    if n < 1000:
        hundreds, rest = divmod(n, 100)
        return f"{_ONES[hundreds]} hundred" + (f" {cardinal(rest)}" if rest else "")
    for size, name in _SCALES:
        if n >= size:
            big, rest = divmod(n, size)
            return f"{cardinal(big)} {name}" + (f" {cardinal(rest)}" if rest else "")
    raise AssertionError("unreachable")


def ordinal(n: int) -> str:
    """8 -> "eighth", 21 -> "twenty-first"."""
    words = cardinal(n)
    head, sep, last = words.rpartition("-") if "-" in words else words.rpartition(" ")
    if last in _ORDINAL_SUFFIX:
        last = _ORDINAL_SUFFIX[last]
    elif last.endswith("y"):
        last = last[:-1] + "ieth"
    else:
        last += "th"
    return f"{head}{sep}{last}"


def digits_spoken(value: str, *, slow: bool = False) -> str:
    """Read a reference one character at a time: "4792" -> "four seven nine two"."""
    parts = [_ONES[int(ch)] if ch.isdigit() else ch.upper() for ch in value if ch.isalnum()]
    return (" ... " if slow else " ").join(parts)


_ORDINAL_WORDS: dict[str, int] = {ordinal(n): n for n in range(1, 20)}
_ORDINAL_WORDS.update({"twentieth": 20, "thirtieth": 30})


def _ordinal_word_value(word: str) -> int | None:
    return _ORDINAL_WORDS.get(word)


def is_ordinal_token(word: str) -> bool:
    """ "8th" or "eighth", as opposed to "8" or "eight"."""
    return bool(re.fullmatch(r"\d{1,2}(?:st|nd|rd|th)", word)) or word in _ORDINAL_WORDS


def small_number(tokens: list[str], i: int) -> tuple[int, int] | None:
    """Read a number from 0 to 99 at tokens[i], written as digits or words.

    Returns (value, index after the number), or None. Accepts ordinals ("eighth", "8th").
    """
    if i >= len(tokens):
        return None
    word = tokens[i]
    digits = re.fullmatch(r"(\d{1,2})(?:st|nd|rd|th)?", word)
    if digits:
        return int(digits.group(1)), i + 1
    value = _WORD_VALUES.get(word)
    if value is None:
        value = _ordinal_word_value(word)
        return (value, i + 1) if value is not None else None
    if value >= 20 and value % 10 == 0 and i + 1 < len(tokens):
        unit = _WORD_VALUES.get(tokens[i + 1])
        if unit is not None and 0 < unit < 10:
            return value + unit, i + 2
        unit = _ordinal_word_value(tokens[i + 1])
        if unit is not None and unit < 10:
            return value + unit, i + 2
    return value, i + 1


def _parse_cardinal(words: list[str]) -> int | None:
    """Words of one cardinal number ("one hundred twenty") to its value, or None."""
    total = 0
    current = 0
    seen = False
    for word in words:
        if word == "and" and seen:
            continue
        if word in _WORD_VALUES and word != "oh":
            current += _WORD_VALUES[word]
        elif word == "hundred" and seen:
            current = max(current, 1) * 100
        elif word in ("thousand", "million", "billion") and seen:
            scale = {"thousand": 1_000, "million": 1_000_000, "billion": 1_000_000_000}[word]
            total += max(current, 1) * scale
            current = 0
        else:
            return None
        seen = True
    return total + current if seen else None


def _chunks(words: list[str]) -> list[int] | None:
    """Split "forty seven ninety two" into [47, 92]: each chunk is a number below 100."""
    values: list[int] = []
    i = 0
    while i < len(words):
        parsed = small_number(words, i)
        if parsed is None or words[i].isdigit():
            return None
        value, i = parsed
        values.append(value)
    return values


_NUMBER_WORDS = frozenset(_WORD_VALUES) | {"hundred", "thousand", "million", "billion"}


def spoken_numbers(text: str) -> set[str]:
    """Every digit string the text could mean.

    "four seven two nine" gives "4729"; "forty seven ninety two" gives "4792" and "139";
    "4 7 2 9" gives "4729" and each digit; "$40.50" gives "40.50", "40" and "50".
    """
    lowered = text.lower().replace(",", "")
    found: set[str] = set()
    for match in re.finditer(r"\d+(?:\.\d+)?", lowered):
        found.add(match.group())
        found.update(match.group().split("."))
    for match in _DIGIT_RUN.finditer(lowered):
        found.add(re.sub(r"[ -]", "", match.group()))

    tokens = _TOKEN.findall(lowered.replace("-", " "))
    run: list[str] = []
    for word in [*tokens, ""]:
        if word in _NUMBER_WORDS or (word == "and" and run):
            run.append(word)
            continue
        while run and run[-1] == "and":
            run.pop()
        if run:
            found.update(_readings(run))
        run = []
    return found


def _readings(words: list[str]) -> set[str]:
    readings: set[str] = set()
    plain = [w for w in words if w != "and"]
    if all(_WORD_VALUES.get(w, 99) < 10 for w in plain):
        readings.add("".join(str(_WORD_VALUES[w]) for w in plain))
    value = _parse_cardinal(words)
    if value is not None:
        readings.add(str(value))
    chunks = _chunks(plain)
    if chunks:
        readings.add("".join(str(c) for c in chunks))
        readings.update(str(c) for c in chunks)
    return readings
