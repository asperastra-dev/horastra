"""
Reads how far a message moves the clock time of a task, such as "an hour earlier".

Small models find these words, but get the sum wrong: "six and a half hours" became 195
minutes. English and Russian are read here, and only if the whole amount is clear: half of
it would replace a right answer of the model with a wrong one. For anything else the caller
has only the number of the model.
"""
import re
from dataclasses import dataclass
from typing import List, Optional

NUMBERS = {
    word: value
    for value, words in {
        1: "one один одну одна", 2: "two два две", 3: "three три", 4: "four четыре", 5: "five пять",
        6: "six шесть", 7: "seven семь", 8: "eight восемь", 9: "nine девять", 10: "ten десять",
        11: "eleven одиннадцать", 12: "twelve двенадцать", 13: "thirteen тринадцать", 14: "fourteen четырнадцать",
        15: "fifteen пятнадцать", 16: "sixteen шестнадцать", 17: "seventeen семнадцать",
        18: "eighteen восемнадцать", 19: "nineteen девятнадцать", 20: "twenty двадцать", 30: "thirty тридцать",
        40: "forty сорок", 50: "fifty пятьдесят", 60: "sixty шестьдесят", 70: "seventy семьдесят",
        80: "eighty восемьдесят", 90: "ninety девяносто", 100: "hundred сто", 200: "двести", 300: "триста",
    }.items()
    for word in words.split()
}
# Every word becomes one letter, and a shift is a pattern of these letters. The others:
# n a number, F a fraction, C a clock time, D a date, _ an unknown word, ; any other sign
LETTERS = {
    word: letter
    for letter, words in {
        "a": "a an",
        "H": "час часик часок hour",  # Also without a number
        "h": "часа часов ч hours h hr hrs",
        "M": "минуту минутку minute",
        "m": "минуты минут мин м minutes min mins m",
        "-": "раньше ранее пораньше earlier",
        "+": "позже позднее попозже later",
        "p": "на by",
        "&": "и and & плюс plus",
        "x": "или or до to либо еще another more / +",  # Two amounts with one of these are not a sum
        "~": "– —",
        "!": "не not",
        "@": "в at",
        "w": "с",
        "o": "of",
        "f": "половиной half",
        "k": "четвертью",
        "P": "пол",
        "Q": "полчаса полчасика",
        "s": "полтора полторы полутора",
        "q": "четверть четверти quarter quarters",
        "c": "пару пара couple",
        ",": ", :",
        ".": ".",
    }.items()
    for word in words.split()
}
ABBREVIATIONS = {"ч", "мин", "м", "h", "hr", "hrs", "min", "mins", "m"}  # Their dot does not end a sentence
THAN = {"than", "чем"}
BEFORE = {"before", "after", "prior", "until", "до", "после", "перед"}
# After "an hour earlier" these do not name another time to count from
OWN_TIME = set(
    "now before usual planned originally it currently "
    "сейчас обычно обычного раньше было стоит планировалось планировал запланировано запланированного "
    "текущего нынешнего прежнего исходного".split()
)
SMALL_WORDS = OWN_TIME | set(
    "на в во с со к ко по для у за и а но или же то это эту этот эти его ее их мне мой мою мои мое нашу свою свой "
    "завтра сегодня послезавтра пожалуйста также тоже утром днем вечером ночью так как потому чтобы если тогда".split()
)
SIGNS = {"½": 0.5, "¼": 0.25, "¾": 0.75}
TOKEN = re.compile(
    r"(?P<D>\d{4}-\d\d-\d\d|\d{1,2}\.\d{1,2}\.\d{2,4})"
    r"|(?P<C>\d{1,2}:[0-5]\d(?!\d))"
    r"|(?P<F>(?:\d+ )?[1-3]/[2-4](?![\d/])|(?:\d+ ?)?[½¼¾])"
    r"|(?P<slashes>\d+(?:/\d+)+)"
    r"|(?P<n>\d+(?:[.,]\d+)?)"
    r"|[^\W\d_]+|[^\w\s]"
)

HOURS = "|".join([
    "[an]?fa?H",  # Half an hour
    "F(?:oa?)?[Hh]",  # But "1/2 an hour" may be January 2
    "C[Hh]",  # 1:30 hours
    "P[Hh]|Q|s[Hh]",  # Half an hour and one and a half in Russian
    "a?n*qo?a?[Hh]",  # A quarter of an hour, three quarters of an hour
    "a?co?[Hh]",  # A couple of hours
    "n+(?:&a?[fq]|w[fk])[Hh]",  # Six and a half hours
    "(?:a?n*H|a?n+h)(?:&a?[fq]|w[fk])?",  # Two hours, an hour and a half
])
MINUTES = "a?n*M|a?n+m"


def _get_amount_pattern(prefix: str, bare_end: str) -> str:
    """The bare minutes are those of "an hour thirty"."""
    return (
        f"(?:(?P<{prefix}hours>{HOURS})(?:(?:&p?)?(?P<{prefix}minutes>{MINUTES})|(?P<{prefix}bare>n+)(?={bare_end}))?"
        f"|(?P<{prefix}only_minutes>{MINUTES}))"
    )


# "Earlier than 2 hours before" is no shift, so with the direction first "by" is needed
SHIFT = re.compile(
    f"p?{_get_amount_pattern('', '[-+]')}(?P<after>[-+])"
    f"|(?P<before>[-+])p{_get_amount_pattern('b_', '[;,.]|$')}"
)
AMOUNT_GOES_ON = re.compile("[&x~w,.]*p?[an]*[FfsqcPQHhMmk]|[&xw~]?n+(?!n*_)|[-+]")


@dataclass
class Shift:
    minutes: int  # Below zero for earlier
    start: int  # Place in the text
    end: int


@dataclass
class _Word:
    text: str
    letter: str
    start: int
    end: int
    value: float = 0


def _normalize(text: str) -> str:
    """Of the same length, so that places in the text stay right."""
    return "".join(low if len(low := char.lower()) == 1 else char for char in text).replace("ё", "е")


def _get_value(text: str, letter: str) -> float:
    if letter == "n":
        return NUMBERS[text] if text in NUMBERS else float(text.replace(",", "."))
    if letter == "C":
        hours, minutes = text.split(":")
        return int(hours) + int(minutes) / 60
    if letter == "F":
        whole, last = re.fullmatch(r"(\d+(?= )|\d+(?=[½¼¾]))? ?(.+)", text).groups()
        part = SIGNS[last] if last in SIGNS else int(last[0]) / int(last[-1])
        return int(whole or 0) + part
    return 0


def _read_words(text: str) -> List[_Word]:
    words = []
    matches = list(TOKEN.finditer(_normalize(text)))
    for i, match in enumerate(matches):
        token = match.group()
        if token == "-" and 0 < i < len(matches) - 1:
            continue  # Twenty-five, half-hour
        if token == "." and i and matches[i - 1].end() == match.start() and matches[i - 1].group() in ABBREVIATIONS:
            continue
        letter = match.lastgroup or ("n" if token in NUMBERS else LETTERS.get(token) or ("_" if token[0].isalpha() else ";"))
        letter = "D" if letter == "slashes" else letter
        words.append(_Word(token, letter, *match.span(), _get_value(token, letter)))
    return words


def _sum_numbers(words: List[_Word]) -> Optional[float]:
    """45 for "forty five". None for numbers that do not belong together."""
    values = [word.value for word in words]
    if len(values) > 1 and any(word.text[0].isdigit() for word in words):
        return None
    for bigger, smaller in zip(values, values[1:]):
        if (bigger, smaller) == (1, 100):  # One hundred
            continue
        if not (bigger >= 100 > smaller or 20 <= bigger < 100 and smaller < 10):
            return None
    return 100 + sum(values[2:]) if values[:2] == [1, 100] else sum(values)


def _get_minutes(words: List[_Word], kind: str) -> Optional[float]:
    words = [word for word in words if word.letter != "a"]
    letters = "".join(word.letter for word in words)
    lead = re.match("n*", letters).end()
    number = _sum_numbers(words[:lead]) if lead else 1
    if number is None:
        return None
    if kind == "bare":
        return number if 10 <= number <= 59 and number == int(number) else None
    unit = next((word.text for word in words if word.text in ("час", "минуту")), "")
    if unit and number == int(number) and (number % 10 != 1 or number % 100 == 11):
        return None  # "На 3 час позже" is an hour later than something at 3
    if kind != "hours":
        return number
    first, rest = letters[lead], letters[lead:]
    if first in "fPQ":
        return 30 if number == 1 else None
    if first in "FC":
        return 60 * words[0].value
    if first in "sqc":
        return {"s": 90, "q": 15 * number, "c": 120}[first]
    return 60 * number + (30 if "f" in rest else 15 if "q" in rest or "k" in rest else 0)


def _is_whole(letters: str, start: int, end: int, is_direction_first: bool) -> bool:
    """Whether nothing around the shift belongs to it too, such as the hour in "1 h, 30 min later"."""
    left = letters[:start]
    if left.endswith("!"):
        return False  # "Not an hour later, but two"
    before = left.rstrip("&x~w,.")
    last, joiners = before[-1:], left[len(before):]
    is_amount = bool(last) and last in "FfsqcPQHhMmk"
    if is_direction_first:
        return not (is_amount and not joiners) and not AMOUNT_GOES_ON.match(letters[end:])
    if re.match("&?p?[anC]*(?:&a?[fq]|w[fk])?[FfsqcPQHhMm]", letters[end:]):
        return False
    is_new = letters[start] in "ap"  # "By" and "an" start an amount
    if last == "n":
        return bool(joiners) and set(joiners) <= set(",.") or is_new and "x" not in joiners and "w" not in joiners
    return not is_amount or is_new and set(joiners) <= set(",.") and (letters[start] == "p" or last != "F" or bool(joiners))


def _read(text: str) -> tuple[List[Shift], int]:
    """The shifts in the text, and how many others it has that are not clear."""
    words = _read_words(text)
    letters = "".join(word.letter for word in words)
    letters = re.sub("(?<=[@w])n+[Hh]", lambda match: "C" * len(match.group()), letters)  # At 14 hours
    shifts, unclear = [], 0
    place = 0
    while match := SHIFT.search(letters, place):
        prefix = "" if match["after"] else "b_"
        place = match.end() - 1 if match["after"] else match.end()  # The direction may belong to what follows
        if not _is_whole(letters, match.start(), match.end(), is_direction_first=bool(prefix)):
            unclear += letters[match.start() - 1:match.start()] != "!"
            continue
        parts = [(kind, *match.span(prefix + kind)) for kind in ("hours", "minutes", "bare", "only_minutes")]
        minutes = [_get_minutes(words[first:last], kind) for kind, first, last in parts if first >= 0]
        if None in minutes or len(minutes) > 1 and minutes[0] % 60:  # "1.5 hours 30 minutes"
            unclear += 1
            continue
        sign = -1 if (match["after"] or match["before"]) == "-" else 1
        shifts.append(Shift(sign * round(sum(minutes)), words[match.start()].start, words[match.end() - 1].end))
    return shifts, unclear


def find_shifts(text: str) -> List[Shift]:
    """Every shift of the clock time that the text names."""
    return _read(text)[0]


def count_unclear_shifts(text: str) -> int:
    """How many shifts the text seems to name that cannot be read for sure, such as "2 or 3 hours later"."""
    return _read(text)[1]


def find_quoted_shifts(words: Optional[str], text: str) -> List[Shift]:
    """The shifts in the text that the quoted words are a part of."""
    whole, quote = _normalize(text), _normalize(words or "").strip()
    places = [match.span() for match in re.finditer(re.escape(quote), whole)] if quote else []
    return [
        shift for shift in find_shifts(text)
        if any(start < shift.end and end > shift.start for start, end in places)
    ]


def is_same_word(first: str, second: str) -> bool:
    """Whether two words differ only in their ending, such as "звонок" and "звонка"."""
    first, second = _normalize(first), _normalize(second)
    common = next((i for i, (a, b) in enumerate(zip(first, second)) if a != b), min(len(first), len(second)))
    return first == second or common >= max(3, min(len(first), len(second)) - 2) and abs(len(first) - len(second)) <= 3


def mentions(text: str, title: str) -> bool:
    """Whether the text has a word of the title, in any form."""
    words = [word.text for word in _read_words(text) if word.letter == "_"]
    return any(
        is_same_word(word, own.text) for own in _read_words(title) if len(own.text) > 2 and own.letter == "_" for word in words
    )


def get_clause(text: str, start: int, end: int) -> str:
    """The part of the sentence with this place, such as "Call an hour later" in "Gym to Friday, but Call an hour later"."""
    line = text.rfind("\n", 0, start) + 1
    text, start, end = text[line:].split("\n")[0], start - line, end - line
    words = _read_words(text)

    def ends_clause(i: int) -> bool:
        goes_on = i + 1 < len(words) and words[i + 1].text in THAN
        return words[i].letter in ",.;~" and not goes_on or words[i].text in ("а", "но", "but")

    ends = [i for i in range(len(words)) if ends_clause(i)]
    first = max((words[i].end for i in ends if words[i].end <= start), default=0)
    last = min((words[i].start for i in ends if words[i].start >= end), default=len(text))
    return text[first:last]


def starts_elsewhere(clause: str, title: str) -> bool:
    """Whether the shift counts from something else than the old time of the task with this title.

    Such as "an hour earlier than the call", "на час раньше звонка" or "an hour before lunch".
    """
    words = [word for word in _read_words(clause) if word.letter not in ",.;~"]
    for i, word in enumerate(words[:-1]):
        following = words[i + 1:]
        if word.text in THAN and following[0].text not in OWN_TIME:
            return True
        if word.text in BEFORE and i and words[i - 1].letter in "HhMmQ":
            return True
        # "Раньше звонка". English needs "than" for it
        if word.letter in "-+" and not word.text.isascii() and following[0].text not in THAN:
            if re.match("C|n+[Hh]", "".join(other.letter for other in following)):
                return True
            is_known = following[0].text in SMALL_WORDS or mentions(following[0].text, title)
            if following[0].letter == "_" and not is_known:
                return True
    return False


def format_shift(minutes: int) -> str:
    """Such as "3 h 15 min later"."""
    hours, rest = divmod(abs(minutes), 60)
    length = " ".join([*([f"{hours} h"] if hours else []), *([f"{rest} min"] if rest else [])])
    return f"{length} {'later' if minutes > 0 else 'earlier'}"
