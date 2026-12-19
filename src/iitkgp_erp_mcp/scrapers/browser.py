from bs4 import BeautifulSoup

from ..auth.login import erp_get
from ..utils.urls import ERP_BASE, resolve_erp_url


def browse_page(path: str) -> dict:
    url = resolve_erp_url(path, base=ERP_BASE)
    resp = erp_get(url)

    soup = BeautifulSoup(resp.text, "html.parser")

    for tag in soup(["script", "style", "link", "meta"]):
        tag.decompose()

    title = soup.find("title")
    title_text = title.get_text().strip() if title else ""

    tables = []
    for table in soup.find_all("table"):
        rows = []
        for row in table.find_all("tr"):
            cells = [cell.get_text().strip() for cell in row.find_all(["td", "th"])]
            if any(cells):
                rows.append(cells)
        if rows:
            tables.append(rows)

    links = []
    for a in soup.find_all("a", href=True):
        text = a.get_text().strip()
        href = a["href"]
        if text and not href.startswith("#") and not href.lower().startswith("javascript"):
            links.append({"text": text, "href": href})

    body_text = soup.get_text(separator="\n", strip=True)
    body_text = "\n".join(line for line in body_text.split("\n") if line.strip())

    return {
        "url": url,
        "title": title_text,
        "tables": tables[:5],
        "links": links[:20],
        "text": body_text[:3000],
    }


def search_erp(query: str) -> list[dict]:
    common_pages = {
        "academic": "Acad/yourAcademicInfo.jsp",
        "grades": "Academic/studentPerformenceUG.htm",
        "attendance": "Academic/studentAttendanceReport.htm",
        "assignments": "Academic/showStudentAssignmentMarks.htm",
        "timetable": "Acad/student/student_timetable.jsp",
        "slots": "Academic/classTTView.htm",
        "breadth": "Academic/breadthListView.htm",
        "registration": "Acad/studentRegCardMain.jsp",
        "fee": "ERPAccounts/studentFees.htm",
        "notices": "IIT_ERP3/showext.htm?link=noticeboard",
        "placements": "TrainingPlacementSSO/Notice.jsp",
        "cdc": "TrainingPlacementSSO/TPStudent.jsp",
        "profile": "Acad/biodataUgView.jsp",
        "library": "extApp/sso/vwLibService.htm",
        "scholarship": "InstituteAccounts/scholStudentLedger.htm",
    }

    results = []
    query_lower = query.lower()
    for key, path in common_pages.items():
        if query_lower in key:
            results.append({"page": key, "path": path, "url": f"{ERP_BASE}/{path}"})

    return results
