"""T1–T3: parsing helpers. Rules: TASKS.md and DATASET.md."""
from __future__ import annotations

import datetime as dt
from decimal import Decimal

no_value = ["", "-", "n/a", "na", "null", "none"]
drop_tokens = ["so'm", "som", "uzs", "usd", "kzt"]
two_places = Decimal("0.01")
utc_plus_5 = dt.timedelta(hours=5)

moment_patterns = [
    "%Y-%m-%d %H:%M:%S", "%Y-%m-%d %H:%M",
    "%Y-%m-%dT%H:%M:%S", "%Y-%m-%dT%H:%M",
    "%d.%m.%Y %H:%M:%S", "%d.%m.%Y %H:%M",
    "%m/%d/%Y %H:%M:%S", "%m/%d/%Y %H:%M",
]
day_patterns = ["%Y-%m-%d", "%d.%m.%Y", "%m/%d/%Y"]


def glue_groups(s, mark):
    chunks = s.split(mark)
    if len(chunks[0]) < 1 or len(chunks[0]) > 3:
        raise ValueError("wrong grouping: " + s)
    for chunk in chunks[1:]:
        if len(chunk) != 3:
            raise ValueError("wrong grouping: " + s)
    return "".join(chunks)


def parse_amount(value) -> Decimal | None:
    """T1. A money string (or int/Decimal) -> Decimal with exactly 2 decimals, None if empty, ValueError if invalid."""
    if value is None:
        return None
    if isinstance(value, int):
        return Decimal(value).quantize(two_places)
    if isinstance(value, Decimal):
        if value != value.quantize(two_places):
            raise ValueError("too many decimals")
        return value.quantize(two_places)
    if not isinstance(value, str):
        raise ValueError("only str, int or Decimal")

    s = value.strip().lower()
    if s in no_value:
        return None

    s = "".join(s.split())
    s = s.replace("$", "")
    for token in drop_tokens:
        s = s.replace(token, "")

    minus = ""
    if s.startswith("-"):
        minus = "-"
        s = s[1:]

    if "." in s and "," in s:
        if s.rfind(".") > s.rfind(","):
            frac_mark = "."
            group_mark = ","
        else:
            frac_mark = ","
            group_mark = "."
        if s.count(frac_mark) != 1:
            raise ValueError("cannot read amount: " + value)
        int_part, frac_part = s.split(frac_mark)
        int_part = glue_groups(int_part, group_mark)
    elif "." in s or "," in s:
        if "." in s:
            mark = "."
        else:
            mark = ","
        pieces = s.split(mark)
        tail = pieces[-1]
        if len(pieces) == 2 and len(tail) in (1, 2):
            int_part = pieces[0]
            frac_part = tail
        elif len(pieces) > 2 or len(tail) == 3:
            int_part = glue_groups(s, mark)
            frac_part = "00"
        else:
            raise ValueError("cannot read amount: " + value)
    else:
        int_part = s
        frac_part = "00"

    if not int_part.isdecimal() or not frac_part.isdecimal() or len(frac_part) > 2:
        raise ValueError("cannot read amount: " + value)

    return Decimal(minus + int_part + "." + frac_part).quantize(two_places)


def parse_datetime(value) -> dt.datetime | None:
    """T2. Any supported timestamp -> NAIVE datetime in Tashkent local time (UTC+5). None if empty."""
    if value is None:
        return None
    s = str(value).strip()
    if s == "":
        return None

    if s.isdecimal():
        if len(s) < 9 or len(s) > 11:
            raise ValueError("cannot read datetime: " + s)
        return dt.datetime(1970, 1, 1) + dt.timedelta(seconds=int(s)) + utc_plus_5

    shift = None
    if s.endswith("Z"):
        shift = dt.timedelta(0)
        s = s[:-1]
    elif len(s) > 6 and s[-6] in "+-" and s[-3] == ":":
        shift = dt.timedelta(hours=int(s[-5:-3]), minutes=int(s[-2:]))
        if s[-6] == "-":
            shift = -shift
        s = s[:-6]

    for pattern in moment_patterns:
        try:
            moment = dt.datetime.strptime(s, pattern)
        except ValueError:
            continue
        if moment.strftime(pattern) != s:
            continue
        if shift is not None:
            moment = moment - shift + utc_plus_5
        return moment

    raise ValueError("cannot read datetime: " + str(value))


def parse_date(value) -> dt.date | None:
    """T2. YYYY-MM-DD, DD.MM.YYYY or MM/DD/YYYY -> date. None if empty."""
    if value is None:
        return None
    s = str(value).strip()
    if s == "":
        return None

    for pattern in day_patterns:
        try:
            moment = dt.datetime.strptime(s, pattern)
        except ValueError:
            continue
        if moment.strftime(pattern) == s:
            return moment.date()

    raise ValueError("cannot read date: " + s)


def parse_weight(value) -> float | None:
    """T3. '1.5', '1,5', '2.25 kg', '1500g' -> kilograms rounded to 3 decimals. None if empty."""
    if value is None:
        return None
    s = str(value).strip().lower()
    if s == "":
        return None

    unit = "kg"
    if s.endswith("kg"):
        s = s[:-2]
    elif s.endswith("g"):
        s = s[:-1]
        unit = "g"
    if s.endswith(" "):
        s = s[:-1]

    below_zero = False
    if s.startswith("-"):
        below_zero = True
        s = s[1:]

    s = s.replace(",", ".")
    halves = s.split(".")
    if len(halves) > 2:
        raise ValueError("cannot read weight: " + str(value))
    for half in halves:
        if not half.isdecimal():
            raise ValueError("cannot read weight: " + str(value))

    number = float(s)
    if unit == "g":
        number = number / 1000
    if below_zero:
        number = -number
    return round(number, 3)


def normalize_phone(value) -> str | None:
    """T3. Any Uzbek phone spelling -> '+998XXXXXXXXX', or None if it isn't a valid Uzbek number."""
    if value is None:
        return None

    nums = ""
    for c in str(value):
        if c in "0123456789":
            nums += c

    if len(nums) == 12 and nums.startswith("998"):
        return "+" + nums
    if len(nums) == 9:
        return "+998" + nums
    if len(nums) == 10 and nums.startswith("8"):
        return "+998" + nums[1:]
    return None
