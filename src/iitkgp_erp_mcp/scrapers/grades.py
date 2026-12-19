import re

from bs4 import BeautifulSoup

from ..auth.login import erp_get, get_roll_number

GRADES_URL = "https://erp.iitkgp.ac.in/Academic/studentPerformenceUG.htm"
GRADE_POINTS = {
    "EX": 10,
    "A": 9,
    "B": 8,
    "C": 7,
    "D": 6,
    "P": 5,
    "F": 0,
}


def _parse_credits(raw: str) -> int:
    text = raw.strip()
    if not text:
        return 0
    try:
        return int(float(text))
    except ValueError:
        match = re.match(r"^\d+", text)
        return int(match.group(0)) if match else 0


def _semester_sort_key(semester: str) -> tuple[int, str]:
    match = re.search(r"\d+", semester)
    return (int(match.group(0)) if match else 10**6, semester)


def fetch_grades(semester: str | None = None) -> list[dict]:
    resp = erp_get(GRADES_URL, params={"rollno": get_roll_number()})
    return parse_grades(resp.text, semester)


def parse_grades(html: str, semester: str | None = None) -> list[dict]:
    soup = BeautifulSoup(html, "html.parser")
    grades = []

    tables = soup.find_all("table")
    for table in tables:
        rows = table.find_all("tr")
        current_sem = None

        for row in rows:
            header = row.find("th")
            if header and "Semester" in header.get_text():
                current_sem = header.get_text().strip()

            cols = row.find_all("td")
            if len(cols) >= 4:
                code = cols[0].get_text().strip()
                credits_raw = cols[2].get_text().strip()
                grade = cols[3].get_text().strip().upper()
                # Skip summary/non-subject rows with no valid credit number
                if not code or not re.match(r"^\d", credits_raw):
                    continue
                subject = {
                    "semester": current_sem,
                    "code": code,
                    "name": cols[1].get_text().strip(),
                    "credits": _parse_credits(credits_raw),
                    "grade": grade,
                    "grade_point": GRADE_POINTS.get(grade, 0),
                }
                if semester is None or current_sem == semester:
                    grades.append(subject)

    return grades


def calculate_cgpa(grades: list[dict], include_failed: bool = True) -> float:
    total_credits = 0
    total_points = 0

    for g in grades:
        grade = (g.get("grade") or "").strip().upper()
        if grade not in GRADE_POINTS:
            continue
        if grade == "F" and not include_failed:
            continue
        credits = g.get("credits", 0)
        gp = g.get("grade_point", GRADE_POINTS[grade])
        total_credits += credits
        total_points += credits * gp

    if total_credits == 0:
        return 0.0
    return round(total_points / total_credits, 2)


def calculate_sgpa(grades: list[dict], semester: str) -> float:
    sem_grades = [g for g in grades if g.get("semester") == semester]
    return calculate_cgpa(sem_grades)


def get_cgpa_trend(grades: list[dict]) -> list[dict]:
    semesters = sorted(
        {g["semester"] for g in grades if g.get("semester")},
        key=_semester_sort_key,
    )
    trend = []
    seen: list[str] = []
    for sem in semesters:
        seen.append(sem)
        sgpa = calculate_sgpa(grades, sem)
        all_up_to = [g for g in grades if g.get("semester") in seen]
        cgpa = calculate_cgpa(all_up_to)
        trend.append({"semester": sem, "sgpa": sgpa, "cgpa": cgpa})
    return trend


def compare_subjects(grades: list[dict], subjects: list[str]) -> list[dict]:
    queries = [s.strip().lower() for s in subjects if s.strip()]
    results = []
    for g in grades:
        code_lower = g.get("code", "").lower()
        name_lower = g.get("name", "").lower()
        if any(q == code_lower or q in name_lower for q in queries):
            results.append(g)
    return results


def what_if_cgpa(grades: list[dict], projected: list[dict]) -> float:
    normalized = []
    for p in projected:
        grade = (p.get("grade") or "").strip().upper()
        normalized.append(
            {
                **p,
                "grade": grade,
                "grade_point": GRADE_POINTS.get(grade, 0),
            }
        )
    return calculate_cgpa(grades + normalized)


def grade_distribution(grades: list[dict]) -> dict:
    dist: dict[str, int] = {}
    for g in grades:
        grade = (g.get("grade") or "").strip().upper()
        if grade:
            dist[grade] = dist.get(grade, 0) + 1
    return dist
