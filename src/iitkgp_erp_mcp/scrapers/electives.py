from bs4 import BeautifulSoup

from ..auth.login import erp_get
from .grades import GRADE_POINTS, _parse_credits

SUBJECT_LIST_URL = "https://erp.iitkgp.ac.in/Academic/breadthListView.htm"


def fetch_available_electives(elective_type: str = "breadth") -> list[dict]:
    resp = erp_get(SUBJECT_LIST_URL)
    return parse_subject_list(resp.text, elective_type)


def parse_subject_list(html: str, elective_type: str) -> list[dict]:
    soup = BeautifulSoup(html, "html.parser")
    subjects = []

    tables = soup.find_all("table")
    for table in tables:
        rows = table.find_all("tr")[1:]
        for row in rows:
            cols = row.find_all("td")
            if len(cols) >= 4:
                subject = {
                    "code": cols[0].get_text().strip(),
                    "name": cols[1].get_text().strip(),
                    "credits": _parse_credits(cols[2].get_text()),
                    "department": cols[3].get_text().strip() if len(cols) > 3 else "",
                    "type": cols[4].get_text().strip() if len(cols) > 4 else "",
                }
                if elective_type.lower() in subject.get("type", "").lower():
                    subjects.append(subject)

    return subjects


def analyze_strengths(grades: list[dict]) -> dict:
    dept_scores: dict[str, dict] = {}
    for g in grades:
        grade = (g.get("grade") or "").strip().upper()
        if grade not in GRADE_POINTS:
            continue

        dept = g["code"][:2] if g.get("code") else "XX"
        if dept not in dept_scores:
            dept_scores[dept] = {"total_points": 0, "total_credits": 0, "subjects": []}

        gp = GRADE_POINTS[grade]
        credits = g.get("credits", 0)
        dept_scores[dept]["total_points"] += gp * credits
        dept_scores[dept]["total_credits"] += credits
        dept_scores[dept]["subjects"].append(g)

    for data in dept_scores.values():
        if data["total_credits"] > 0:
            data["avg_gpa"] = round(data["total_points"] / data["total_credits"], 2)
        else:
            data["avg_gpa"] = 0.0

    return dept_scores


def recommend_electives(
    grades: list[dict], available: list[dict] | None = None
) -> list[dict]:
    strengths = analyze_strengths(grades)

    strong_depts = sorted(
        strengths.items(),
        key=lambda x: x[1]["avg_gpa"],
        reverse=True,
    )

    if available:
        scored_electives = []
        for elective in available:
            dept = elective["code"][:2]
            dept_data = strengths.get(dept, {"avg_gpa": 5.0})
            scored_electives.append(
                {
                    **elective,
                    "predicted_comfort": dept_data["avg_gpa"],
                    "reasoning": f"Based on your {dept_data['avg_gpa']}/10 avg in {dept} subjects",
                }
            )
        scored_electives.sort(key=lambda x: x["predicted_comfort"], reverse=True)
        return scored_electives[:10]

    recommendations = []
    for dept_code, data in strong_depts[:5]:
        recommendations.append(
            {
                "department_code": dept_code,
                "your_avg_gpa": data["avg_gpa"],
                "subjects_taken": len(data["subjects"]),
                "reasoning": f"You average {data['avg_gpa']}/10 in {dept_code} subjects",
            }
        )
    return recommendations


def find_strong_weak_subjects(grades: list[dict]) -> dict:
    graded = [
        g
        for g in grades
        if (g.get("grade") or "").strip().upper() in GRADE_POINTS
    ]
    if not graded:
        return {"strong": [], "weak": []}

    desc = sorted(
        graded,
        key=lambda x: GRADE_POINTS[(x.get("grade") or "").strip().upper()],
        reverse=True,
    )
    asc = sorted(
        graded,
        key=lambda x: GRADE_POINTS[(x.get("grade") or "").strip().upper()],
    )

    return {
        "strong": desc[:5],
        "weak": asc[:5],
    }
