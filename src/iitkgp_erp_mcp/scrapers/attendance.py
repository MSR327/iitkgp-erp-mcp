import math

from bs4 import BeautifulSoup

from ..auth.login import erp_get, get_roll_number

ATTENDANCE_URL = "https://erp.iitkgp.ac.in/Academic/studentAttendanceReport.htm"


def _parse_int(raw: str) -> int:
    text = raw.strip()
    if not text:
        return 0
    try:
        return int(float(text))
    except ValueError:
        return 0


def fetch_attendance() -> list[dict]:
    resp = erp_get(ATTENDANCE_URL, params={"rollno": get_roll_number()})
    return parse_attendance(resp.text)


def parse_attendance(html: str) -> list[dict]:
    soup = BeautifulSoup(html, "html.parser")
    records = []

    table = soup.find("table", {"id": "attendence_report"})
    if not table:
        tables = soup.find_all("table")
        table = tables[0] if tables else None

    if not table:
        return records

    rows = table.find_all("tr")[1:]  # skip header
    for row in rows:
        cols = row.find_all("td")
        if len(cols) >= 5:
            total = _parse_int(cols[3].get_text())
            present = _parse_int(cols[4].get_text())
            percentage = round((present / total) * 100, 1) if total > 0 else 0.0

            records.append(
                {
                    "code": cols[0].get_text().strip(),
                    "name": cols[1].get_text().strip(),
                    "type": cols[2].get_text().strip(),
                    "total_classes": total,
                    "present": present,
                    "percentage": percentage,
                }
            )

    return records


def attendance_alerts(records: list[dict], threshold: float = 80.0) -> list[dict]:
    return [r for r in records if r["percentage"] < threshold]


def classes_to_attend(record: dict, threshold: float = 80.0) -> int:
    if threshold <= 0:
        return 0
    if threshold >= 100:
        return 0 if record["present"] == record["total_classes"] else -1

    total = record["total_classes"]
    present = record["present"]
    if total == 0:
        return 0
    if (present / total) * 100 >= threshold:
        return 0

    # Need: (present + x) / (total + x) >= threshold / 100
    t = threshold / 100
    x = (t * total - present) / (1 - t)
    return max(0, math.ceil(x - 1e-9))


def classes_can_skip(record: dict, threshold: float = 80.0) -> int:
    if threshold <= 0:
        return 0
    total = record["total_classes"]
    present = record["present"]
    if total == 0 or (present / total) * 100 <= threshold:
        return 0

    # Need: present / (total + x) >= threshold / 100
    t = threshold / 100
    x = (present - t * total) / t
    return max(0, math.floor(x + 1e-9))
