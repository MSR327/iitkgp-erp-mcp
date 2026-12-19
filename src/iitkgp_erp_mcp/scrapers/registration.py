from bs4 import BeautifulSoup

from ..auth.login import erp_get, get_roll_number
from .grades import _parse_credits

ACAD_INFO_URL = "https://erp.iitkgp.ac.in/Acad/yourAcademicInfo.jsp"
REGISTERED_SUBJECTS_URL = "https://erp.iitkgp.ac.in/Acad/studentRegCardMain.jsp"


def fetch_registered_subjects() -> list[dict]:
    # Warm the Acad SSO session before requesting the registration card sub-page
    erp_get(ACAD_INFO_URL)
    resp = erp_get(
        REGISTERED_SUBJECTS_URL,
        include_sso=False,
        params={"rollno": get_roll_number()},
    )
    return parse_registered_subjects(resp.text)


def parse_registered_subjects(html: str) -> list[dict]:
    soup = BeautifulSoup(html, "html.parser")
    subjects = []

    table = soup.find("table")
    if not table:
        return subjects

    rows = table.find_all("tr")[1:]
    for row in rows:
        cols = row.find_all("td")
        if len(cols) >= 4:
            subjects.append(
                {
                    "code": cols[0].get_text().strip(),
                    "name": cols[1].get_text().strip(),
                    "credits": _parse_credits(cols[2].get_text()),
                    "type": cols[3].get_text().strip() if len(cols) > 3 else "",
                    "slot": cols[4].get_text().strip() if len(cols) > 4 else "",
                    "prof": cols[5].get_text().strip() if len(cols) > 5 else "",
                }
            )

    return subjects


def get_credit_summary(subjects: list[dict]) -> dict:
    summary: dict = {"total": 0, "by_type": {}}
    for s in subjects:
        summary["total"] += s["credits"]
        stype = s["type"] or "Unknown"
        if stype not in summary["by_type"]:
            summary["by_type"][stype] = {"credits": 0, "count": 0, "subjects": []}
        summary["by_type"][stype]["credits"] += s["credits"]
        summary["by_type"][stype]["count"] += 1
        summary["by_type"][stype]["subjects"].append(s["code"])

    return summary


def check_slot_conflicts(subjects: list[dict]) -> list[dict]:
    slot_map: dict[str, str] = {}
    conflicts = []

    for s in subjects:
        if not s.get("slot"):
            continue
        for slot in s["slot"].split(","):
            slot = slot.strip()
            if not slot:
                continue
            label = f"{s['code']} ({s['name']})"
            if slot in slot_map:
                conflicts.append(
                    {
                        "slot": slot,
                        "subject_1": slot_map[slot],
                        "subject_2": label,
                    }
                )
            else:
                slot_map[slot] = label

    return conflicts
