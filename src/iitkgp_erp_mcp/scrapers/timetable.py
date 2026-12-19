import hashlib
import re
from datetime import datetime, timedelta, timezone

from bs4 import BeautifulSoup

from ..auth.login import erp_get

TIMETABLE_URL = "https://erp.iitkgp.ac.in/Acad/student/student_timetable.jsp"

SLOT_TIMINGS = {
    "A": "08:00-08:55",
    "B": "09:00-09:55",
    "C": "10:00-10:55",
    "D": "11:00-11:55",
    "E": "12:00-12:55",
    "F": "14:00-14:55",
    "G": "15:00-15:55",
    "H": "16:00-16:55",
    "I": "17:00-17:55",
    "J": "18:00-18:55",
}

DAYS = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday"]


def _escape_ics_text(value: str) -> str:
    return (
        value.replace("\\", "\\\\")
        .replace(";", r"\;")
        .replace(",", r"\,")
        .replace("\r\n", r"\n")
        .replace("\n", r"\n")
    )


def _normalize_time_part(part: str) -> str:
    """Convert ERP time like '8:0:AM' or '2:55:PM' into 24-hour 'HH:MM'."""
    match = re.match(r"^\s*(\d{1,2}):(\d{1,2})(?::(AM|PM))?\s*$", part, re.IGNORECASE)
    if not match:
        return part.strip()
    hour = int(match.group(1))
    minute = int(match.group(2))
    ampm = (match.group(3) or "").upper()
    if ampm == "PM" and hour != 12:
        hour += 12
    elif ampm == "AM" and hour == 12:
        hour = 0
    return f"{hour:02d}:{minute:02d}"


def _normalize_time_range(raw: str) -> str:
    if "-" not in raw:
        return SLOT_TIMINGS.get(raw.strip(), raw.strip())
    start, end = raw.split("-", 1)
    return f"{_normalize_time_part(start)}-{_normalize_time_part(end)}"


def _normalize_day(label: str) -> str:
    cleaned = label.strip().lower()
    for day in DAYS:
        if day.lower().startswith(cleaned[:3]):
            return day
    return label.strip()


def fetch_timetable() -> list[dict]:
    resp = erp_get(TIMETABLE_URL)
    return parse_timetable(resp.text)


def parse_timetable(html: str) -> list[dict]:
    """Parse IIT KGP ERP student_timetable.jsp (rows=Days, columns=time slots)."""
    soup = BeautifulSoup(html, "html.parser")
    timetable = []

    table = None
    for t in soup.find_all("table"):
        first_row = t.find("tr")
        if first_row and "Day Name" in first_row.get_text():
            # Prefer the innermost timetable grid (table[1] on student_timetable.jsp)
            if not t.find("table"):
                table = t
                break
            table = t

    if not table:
        return timetable

    rows = table.find_all("tr")
    if len(rows) < 2:
        return timetable

    header_cells = [c.get_text(" ", strip=True) for c in rows[0].find_all(["th", "td"])]
    slot_headers = header_cells[1:]

    for row in rows[1:]:
        cols = row.find_all(["th", "td"])
        if len(cols) < 2:
            continue

        day = _normalize_day(cols[0].get_text(" ", strip=True))
        col_idx = 0
        for cell in cols[1:]:
            try:
                span = int(cell.get("colspan") or 1)
            except ValueError:
                span = 1

            text = " ".join(cell.get_text("\n", strip=True).split())
            if text and col_idx < len(slot_headers):
                start_range = _normalize_time_range(slot_headers[col_idx])
                end_idx = min(col_idx + span - 1, len(slot_headers) - 1)
                end_range = _normalize_time_range(slot_headers[end_idx])
                if span > 1 and "-" in start_range and "-" in end_range:
                    timing = f"{start_range.split('-', 1)[0]}-{end_range.split('-', 1)[1]}"
                else:
                    timing = start_range

                timetable.append(
                    {
                        "day": day,
                        "slot": slot_headers[col_idx],
                        "time": timing,
                        "subject": text,
                        "room": extract_room(cell),
                    }
                )
            col_idx += span

    return timetable


def extract_room(cell) -> str:
    small = cell.find("small")
    if small:
        return small.get_text().strip()
    text = cell.get_text().strip()
    parts = text.split("\n")
    return parts[-1].strip() if len(parts) > 1 else ""


def get_today_schedule(timetable: list[dict]) -> list[dict]:
    today_idx = datetime.now().weekday()
    today = DAYS[today_idx] if today_idx < len(DAYS) else None
    if not today:
        return []
    return sorted(
        [e for e in timetable if e["day"] == today],
        key=lambda x: x["time"],
    )


def get_day_schedule(timetable: list[dict], day: str) -> list[dict]:
    day_lower = day.lower()
    matches = [e for e in timetable if e["day"].lower().startswith(day_lower)]
    return sorted(matches, key=lambda x: x["time"])


def find_prof_classes(timetable: list[dict], prof_name: str) -> list[dict]:
    needle = prof_name.lower()
    return [
        e
        for e in timetable
        if needle in e["subject"].lower() or needle in e.get("prof", "").lower()
    ]


def generate_ics(timetable: list[dict], semester_start: str = "") -> str:
    dtstamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    lines = [
        "BEGIN:VCALENDAR",
        "VERSION:2.0",
        "PRODID:-//iitkgp-erp-mcp//EN",
        "CALSCALE:GREGORIAN",
    ]

    if not semester_start:
        today = datetime.now().date()
        days_ahead = (7 - today.weekday()) % 7 or 7
        monday = today + timedelta(days=days_ahead)
    else:
        parsed = datetime.strptime(semester_start, "%Y-%m-%d").date()
        # Align to the Monday of the week containing semester_start
        monday = parsed - timedelta(days=parsed.weekday())

    for entry in timetable:
        if not entry.get("time") or "-" not in entry["time"]:
            continue

        day_idx = DAYS.index(entry["day"]) if entry["day"] in DAYS else -1
        if day_idx < 0:
            continue

        event_date = monday + timedelta(days=day_idx)
        start_time, end_time = (p.strip() for p in entry["time"].split("-", 1))

        dtstart = event_date.strftime("%Y%m%d") + "T" + start_time.replace(":", "") + "00"
        dtend = event_date.strftime("%Y%m%d") + "T" + end_time.replace(":", "") + "00"

        uid_seed = f"{entry['day']}|{entry['slot']}|{dtstart}|{entry['subject']}"
        uid = hashlib.sha256(uid_seed.encode("utf-8")).hexdigest()[:16] + "@iitkgp-erp-mcp"

        lines.extend(
            [
                "BEGIN:VEVENT",
                f"UID:{uid}",
                f"DTSTAMP:{dtstamp}",
                f"DTSTART:{dtstart}",
                f"DTEND:{dtend}",
                f"SUMMARY:{_escape_ics_text(entry['subject'])}",
                f"LOCATION:{_escape_ics_text(entry.get('room', ''))}",
                "RRULE:FREQ=WEEKLY;COUNT=16",
                "END:VEVENT",
            ]
        )

    lines.append("END:VCALENDAR")
    return "\r\n".join(lines)
