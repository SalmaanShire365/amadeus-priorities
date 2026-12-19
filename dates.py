"""Date words -> due date, worked out in code (the model only copies the words).

Two steps:
  anchor_for(text, evidence, ...)  which date was this line written on?
  resolve(words, anchor)           what date do these words mean, seen from that anchor?
Stdlib only.
"""

import calendar
import datetime as dt
import re

MONTHS = {m.lower(): i for i, m in enumerate(calendar.month_abbr) if m}
WEEKDAYS = {d.lower()[:3]: i for i, d in enumerate(calendar.day_name)}
MON = r"(jan|feb|mar|apr|may|jun|jul|aug|sep|sept|oct|nov|dec)[a-z]*\.?"
# whole weekday words only: "month", "monitor", "satisfied" and "sunk" are not weekdays
DOW = r"(monday|tuesday|wednesday|thursday|friday|saturday|sunday|mon|tues|tue|wed|thurs|thur|thu|fri|sat|sun)\.?(?![a-z])"

ISO = re.compile(r"\b(\d{4})-(\d{2})-(\d{2})\b")
D_MON_Y = re.compile(rf"\b(\d{{1,2}})(?:st|nd|rd|th)?\s+{MON}(?:,?\s+(\d{{4}}))?", re.I)
MON_D_Y = re.compile(rf"\b{MON}\s+(\d{{1,2}})(?:st|nd|rd|th)?(?:,?\s+(\d{{4}}))?", re.I)
DOW_THE_D = re.compile(rf"\b{DOW}\s+(?:the\s+)?(\d{{1,2}})(?:st|nd|rd|th)\b", re.I)
THE_D = re.compile(r"\bthe\s+(\d{1,2})(?:st|nd|rd|th)\b", re.I)
DOW_ONLY = re.compile(rf"\b{DOW}\b", re.I)


def _date(y, m, d):
    try:
        return dt.date(y, m, d)
    except ValueError:
        return None


def _near_year(m, d, anchor):
    """A date written without a year: pick the year that puts it nearest the anchor."""
    options = [_date(anchor.year + k, m, d) for k in (-1, 0, 1)]
    options = [o for o in options if o]
    return min(options, key=lambda o: abs((o - anchor).days)) if options else None


def explicit_date(s, anchor=None):
    """A written-out date in s, or None. Years may be missing if an anchor is given."""
    m = ISO.search(s)
    if m:
        return _date(*map(int, m.groups()))
    for rx, order in ((D_MON_Y, "dmy"), (MON_D_Y, "mdy")):
        m = rx.search(s)
        if m:
            if order == "dmy":
                day, mon, year = m.group(1), m.group(2), m.group(3)
            else:
                mon, day, year = m.group(1), m.group(2), m.group(3)
            mon = MONTHS.get(mon.lower()[:3])
            if not mon:
                continue
            if year:
                return _date(int(year), mon, int(day))
            if anchor:
                return _near_year(mon, int(day), anchor)
    return None


# ---------------------------------------------------------------- number words for notice regex

NUMBER_WORDS = {
    "one": 1, "two": 2, "three": 3, "four": 4, "five": 5,
    "six": 6, "seven": 7, "eight": 8, "nine": 9, "ten": 10,
    "eleven": 11, "twelve": 12, "thirteen": 13, "fourteen": 14, "fifteen": 15,
    "sixteen": 16, "seventeen": 17, "eighteen": 18, "nineteen": 19, "twenty": 20,
    "thirty": 30, "forty": 40, "fifty": 50, "sixty": 60, "seventy": 70,
    "eighty": 80, "ninety": 90,
}

# "within 30 days of this notice", "within thirty (30) days of this letter", etc.
NOTICE = re.compile(
    r"\b(?:(?:within|no\s+later\s+than|not\s+later\s+than)\s+)?"
    r"(\d+|(?:twenty|thirty|forty|fifty|sixty|seventy|eighty|ninety)(?:[- ](?:one|two|three|four|five|six|seven|eight|nine))?"
    r"|" + "|".join(sorted(NUMBER_WORDS, key=len, reverse=True)) + r")"
    r"(?:\s*\((\d+)\))?"
    r"\s+(?:calendar\s+)?(?:business\s+|working\s+)?(?:day|week)s?\s+"
    r"(?:of|from|after)\s+"
    r"(?:the\s+date\s+of\s+)?"
    r"(?:this|the)\s+"
    r"(?:notice|letter|email|e-mail|message|order|notification)\b",
    re.I,
)


def notice_offset(words):
    """Parse a relative-to-notice phrase. Returns (n, unit, business) or None."""
    m = NOTICE.search(words)
    if not m:
        return None
    word = m.group(1).lower()
    digits = m.group(2)
    if word.isdigit():
        n = int(word)
    else:
        n = sum(NUMBER_WORDS.get(p, 0) for p in re.split(r"[- ]", word)) or None
    if digits:
        n = int(digits)
    unit = "days" if "day" in m.group(0).lower() else "weeks"
    business = unit == "days" and bool(re.search(r"business|working", m.group(0), re.I))
    if n is None or n == 0:
        return None
    return (n, unit, business)


# ---------------------------------------------------------------- document date helpers

def document_date(text, file_name=""):
    """(date, how) — the date the email or letter was written.

    (a) first email header Date:/Sent: line,
    (b) letter date line in the first 15 non-empty lines,
    (c) ISO date in file_name.
    Returns (None, "no date on the email or letter") when nothing is found.
    """
    # (a) email header Date:/Sent:
    for line in text.splitlines():
        if re.search(r"^(date:|sent:)\s", line, re.I):
            d = explicit_date(line)
            if d:
                return d, "Date: header"
    # (b) letter date line — first 15 non-empty lines, standalone date
    count = 0
    for line in text.splitlines():
        stripped = line.strip()
        if not stripped:
            continue
        count += 1
        if count > 15:
            break
        d = explicit_date(stripped)
        rest = re.sub(r"^date:", "", stripped, flags=re.I)
        for rx in (ISO, D_MON_Y, MON_D_Y, DOW_ONLY):
            rest = rx.sub("", rest, count=1)
        if d and not re.search(r"\w", rest):  # the line is only a date
            return d, "date line in the letter"
    # (c) file name
    m = ISO.search(file_name)
    if m:
        return _date(*map(int, m.groups())), "file name"
    return None, "no date on the email or letter"


def add_offset(anchor, n, unit, business):
    """Add n unit(s) to anchor. Business/working days skip weekends."""
    if business:
        remaining = n
        current = anchor
        while remaining > 0:
            current = current + dt.timedelta(days=1)
            if current.weekday() < 5:  # Mon-Fri
                remaining -= 1
        return current
    if unit == "weeks":
        return anchor + dt.timedelta(days=n * 7)
    return anchor + dt.timedelta(days=n)


# ---------------------------------------------------------------- anchors

HEADER = re.compile(r"^\s*(date:|sent:|\[|-\s|\*\s|voicemail|\d{4}-\d{2}-\d{2})", re.I)


def _line_date(line, fallback_year):
    """A date that marks when a line was written: at its start, or on a Date:/voicemail header."""
    if not HEADER.search(line) and not ISO.match(line.strip()):
        return None
    head = line.strip()[:60]
    d = explicit_date(head)
    if d:
        return d
    m = re.search(rf"{DOW},?\s+(\d{{1,2}})\s+{MON}", head, re.I)
    if m and fallback_year:
        mon = MONTHS.get(m.group(3).lower()[:3])
        return _near_year(mon, int(m.group(2)), fallback_year)
    return None


def anchor_for(text, evidence, file_name="", mtime=None, today=None):
    """(anchor date, how it was found, strong?) for the line the evidence came from.

    Order: the dated line at or above the evidence (chat lines, CSV rows, Date: headers),
    then a date in the file name, then the file's modified time (weak).
    """
    lines = text.splitlines()
    ev = (evidence or "").strip().lower()[:40]
    at = next((i for i, l in enumerate(lines) if ev and ev[:25] in l.lower()), None)
    dated = [(i, _line_date(l, today)) for i, l in enumerate(lines)]
    dated = [(i, d) for i, d in dated if d]
    if dated:
        above = [d for i, d in dated if at is None or i <= at]
        d = above[-1] if above else dated[0][1]
        return d, "date on the line or header", True
    m = ISO.search(file_name)
    if m:
        return _date(*map(int, m.groups())), "file name", True
    if mtime:
        return dt.date.fromtimestamp(mtime), "file modified time", False
    return None, "no date found", False


# ---------------------------------------------------------------- resolving words

def resolve(words, anchor):
    """(due date or None, note). Weekdays mean the next such day after the anchor."""
    if not words:
        return None, "no date words"
    w = words.lower()
    # --- notice-relative ---
    no = notice_offset(words)
    if no:
        if anchor is not None:
            n, unit, business = no
            return add_offset(anchor, n, unit, business), "days from the notice"
        return None, "relative words but no anchor"
    # --- explicit date ---
    d = explicit_date(words, anchor)
    if d:
        return d, "written date"
    if anchor is None:
        return None, "relative words but no anchor"
    m = DOW_THE_D.search(w) or THE_D.search(w)
    if m:  # "Friday the 11th": the next 11th on or after the anchor
        day = int(m.groups()[-1])
        for k in range(0, 3):
            y, mo = divmod(anchor.month - 1 + k, 12)
            c = _date(anchor.year + y, mo + 1, day)
            if c and c >= anchor:
                return c, "day of month"
    if re.search(r"\btoday\b|\btonight\b|\basap\b", w):
        return anchor, "today"
    if "tomorrow" in w:
        return anchor + dt.timedelta(days=1), "tomorrow"
    if re.search(r"end of (the )?month|month[- ]end", w):
        return anchor.replace(day=calendar.monthrange(anchor.year, anchor.month)[1]), "end of month"
    if re.search(r"end of (the )?week", w):
        return anchor + dt.timedelta(days=(4 - anchor.weekday()) % 7), "end of week (Friday)"
    m = DOW_ONLY.search(w)
    if m:
        target = WEEKDAYS[m.group(1)[:3]]
        delta = (target - anchor.weekday()) % 7 or 7
        if "next " + m.group(0) in w and delta < 7 and anchor.weekday() < target:
            delta += 7  # "next Friday" said early in the week: the Friday after this one
        return anchor + dt.timedelta(days=delta), "weekday after the anchor"
    return None, "words not understood"


def _source_line(text, evidence):
    ev = (evidence or "").strip().lower()[:25]
    return next((l for l in text.splitlines() if ev and ev in l.lower()), evidence or "")


LEADING_DATE = re.compile(rf"^\W*(?:\d{{4}}-\d{{2}}-\d{{2}}(?:[ T]\d{{1,2}}:\d{{2}})?|{DOW},?\s+\d{{1,2}}\s+{MON}(?:\s+\d{{4}})?(?:\s+\d{{1,2}}:\d{{2}})?)\W*", re.I)
DATE_HINT = re.compile(rf"\d{{4}}-\d{{2}}-\d{{2}}|\b{MON}\s+\d|\b\d{{1,2}}\s+{MON}|\b{DOW}\b|tomorrow|today|end of (the )?(month|week)", re.I)


def due_for(words, text, evidence, file_name="", mtime=None, today=None):
    """Everything extract() needs: due, and a note for the dashboard."""
    due, note = _due_for(words, text, evidence, file_name, mtime, today)
    anchor, _, strong = anchor_for(text, evidence, file_name, mtime, today)
    if due and strong and due == anchor:
        # The words were probably the line's own timestamp (a chat time, a CSV row date).
        rest = LEADING_DATE.sub("", _source_line(text, evidence), count=1)
        m = DATE_HINT.search(rest)
        if m:
            again, n2 = _due_for(rest[m.start():m.start() + 40], text, evidence, file_name, mtime, today)
            if again and again != anchor:
                return again, f"{n2} (the first date given was the day the line was written)"
        if not re.search(r"\btoday\b|\btonight\b|asap", (words or "").lower()):
            return None, f"'{words}' is the day this line was written, not a due date"
    return due, note


def _due_for(words, text, evidence, file_name="", mtime=None, today=None):
    anchor, how, strong = anchor_for(text, evidence, file_name, mtime, today)
    # --- notice-relative ---
    if words:
        no = notice_offset(words)
        if no:
            doc_date, how_doc = document_date(text, file_name)
            if doc_date is None:
                return None, f"'{words}' counts from the date of the email or letter, which isn't known"
            n, unit, business = no
            return add_offset(doc_date, n, unit, business), \
                f"{n} {unit} from the notice date: '{words}' from {doc_date} ({how_doc})"
    if words and explicit_date(words) and not re.search(DOW_ONLY.pattern + r"\s+(the\s+)?\d", words, re.I):
        d = explicit_date(words)
        return d, f"written date ({words})"
    if words and not strong:
        return None, f"'{words}' needs a date to count from; only the {how} ({anchor}) is known"
    due, note = resolve(words, anchor)
    return due, f"{note}: '{words}' from {anchor} ({how})" if words else note
