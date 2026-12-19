import json

try:
    from mcp.server.mcpserver import MCPServer
except ImportError:  # pragma: no cover - mcp 1.x compatibility
    from mcp.server.fastmcp import FastMCP as MCPServer

from .auth.login import is_logged_in, login, logout
from .scrapers.attendance import (
    attendance_alerts,
    classes_can_skip,
    classes_to_attend,
    fetch_attendance,
)
from .scrapers.browser import browse_page, search_erp
from .scrapers.electives import (
    analyze_strengths,
    fetch_available_electives,
    find_strong_weak_subjects,
    recommend_electives,
)
from .scrapers.grades import (
    calculate_cgpa,
    calculate_sgpa,
    compare_subjects,
    fetch_grades,
    get_cgpa_trend,
    grade_distribution,
    what_if_cgpa,
)
from .scrapers.notices import fetch_academic_notices, search_notices
from .scrapers.placements import (
    fetch_notice_detail,
    fetch_placement_notices,
    filter_notices,
)
from .scrapers.registration import (
    check_slot_conflicts,
    fetch_registered_subjects,
    get_credit_summary,
)
from .scrapers.timetable import (
    fetch_timetable,
    find_prof_classes,
    generate_ics,
    get_day_schedule,
    get_today_schedule,
)
from .utils import cache

mcp = MCPServer(
    name="iitkgp-erp",
    instructions="MCP server for IIT Kharagpur ERP",
)


def _get_cached(key: str, fetcher, ttl: int = 300):
    cached = cache.get(key)
    if cached is not None:
        return cached
    value = fetcher()
    cache.set(key, value, ttl=ttl)
    return value


def _get_grades_cached() -> list[dict]:
    return _get_cached("grades", fetch_grades, ttl=600)


def _get_attendance_cached() -> list[dict]:
    return _get_cached("attendance", fetch_attendance, ttl=600)


def _get_timetable_cached() -> list[dict]:
    return _get_cached("timetable", fetch_timetable, ttl=3600)


def _get_registered_cached() -> list[dict]:
    return _get_cached("registered_subjects", fetch_registered_subjects, ttl=600)


@mcp.tool()
def erp_login(otp: str = "", security_answer: str = "") -> str:
    """Two-step live OTP login to IIT KGP ERP.

    Step 1: Call with no otp to request an OTP email (pass security_answer if not saved in keychain).
    Step 2: Call with otp='<code from email>' to complete login.
    The OTP is held only in memory for the signin request and is never written to disk or keychain.
    """
    try:
        status, _ = login(
            otp_input=otp or None,
            security_answer=security_answer or None,
        )
        if status == "otp_requested":
            return (
                "OTP sent to your registered email. "
                "Call erp_login(otp='...') to finish logging in. "
                "The OTP is used in memory only and is never stored."
            )
        return "Successfully logged in to ERP."
    except Exception as e:
        return f"Login failed: {e}"


@mcp.tool()
def erp_logout() -> str:
    """Logout from ERP and clear the in-memory session and any pending OTP state."""
    logout()
    return "Logged out."


@mcp.tool()
def get_grades(semester: str = "") -> str:
    """Fetch grades. Pass semester like 'Semester 3' to filter, or leave empty for all."""
    if not is_logged_in():
        return "Not logged in. Use erp_login first."
    try:
        grades = _get_grades_cached()
        if semester:
            grades = [g for g in grades if g.get("semester") == semester]
        if not grades:
            return "No grades found."
        return json.dumps(grades, indent=2)
    except Exception as e:
        return f"Error fetching grades: {e}"


@mcp.tool()
def get_cgpa() -> str:
    """Get your current CGPA."""
    if not is_logged_in():
        return "Not logged in. Use erp_login first."
    try:
        grades = _get_grades_cached()
        cgpa = calculate_cgpa(grades)
        return f"Your CGPA: {cgpa}"
    except Exception as e:
        return f"Error: {e}"


@mcp.tool()
def get_sgpa(semester: str) -> str:
    """Get SGPA for a specific semester. Example: 'Semester 3'"""
    if not is_logged_in():
        return "Not logged in. Use erp_login first."
    try:
        grades = _get_grades_cached()
        sgpa = calculate_sgpa(grades, semester)
        return f"SGPA for {semester}: {sgpa}"
    except Exception as e:
        return f"Error: {e}"


@mcp.tool()
def get_cgpa_trend_tool() -> str:
    """Get semester-wise CGPA and SGPA progression."""
    if not is_logged_in():
        return "Not logged in. Use erp_login first."
    try:
        grades = _get_grades_cached()
        trend = get_cgpa_trend(grades)
        return json.dumps(trend, indent=2)
    except Exception as e:
        return f"Error: {e}"


@mcp.tool()
def compare_subjects_tool(subjects: str) -> str:
    """Compare performance across subjects. Pass comma-separated codes or partial names.
    Example: 'CS10001,MA10001' or 'Programming,Mathematics'"""
    if not is_logged_in():
        return "Not logged in. Use erp_login first."
    try:
        subject_list = [s.strip() for s in subjects.split(",") if s.strip()]
        grades = _get_grades_cached()
        results = compare_subjects(grades, subject_list)
        if not results:
            return "No matching subjects found."
        return json.dumps(results, indent=2)
    except Exception as e:
        return f"Error: {e}"


@mcp.tool()
def what_if_cgpa_tool(projected_grades: str) -> str:
    """Calculate projected CGPA with hypothetical grades.
    Pass as JSON: [{"credits": 4, "grade": "A"}, {"credits": 3, "grade": "B"}]"""
    if not is_logged_in():
        return "Not logged in. Use erp_login first."
    try:
        projected = json.loads(projected_grades)
        grades = _get_grades_cached()
        new_cgpa = what_if_cgpa(grades, projected)
        current = calculate_cgpa(grades)
        return f"Current CGPA: {current}\nProjected CGPA: {new_cgpa}"
    except json.JSONDecodeError:
        return 'Invalid JSON. Use format: [{"credits": 4, "grade": "A"}]'
    except Exception as e:
        return f"Error: {e}"


@mcp.tool()
def get_grade_distribution_tool() -> str:
    """Get your grade distribution (count of each grade)."""
    if not is_logged_in():
        return "Not logged in. Use erp_login first."
    try:
        grades = _get_grades_cached()
        dist = grade_distribution(grades)
        return json.dumps(dist, indent=2)
    except Exception as e:
        return f"Error: {e}"


@mcp.tool()
def get_attendance() -> str:
    """Get attendance for all subjects in current semester."""
    if not is_logged_in():
        return "Not logged in. Use erp_login first."
    try:
        records = _get_attendance_cached()
        if not records:
            return "No attendance data found."
        return json.dumps(records, indent=2)
    except Exception as e:
        return f"Error: {e}"


@mcp.tool()
def get_attendance_alerts(threshold: float = 80.0) -> str:
    """Get subjects where attendance is below threshold (default 80%)."""
    if not is_logged_in():
        return "Not logged in. Use erp_login first."
    try:
        records = _get_attendance_cached()
        alerts = attendance_alerts(records, threshold)
        if not alerts:
            return f"All subjects above {threshold}% attendance. You're safe!"
        return json.dumps(alerts, indent=2)
    except Exception as e:
        return f"Error: {e}"


@mcp.tool()
def can_i_skip(subject_code: str, threshold: float = 80.0) -> str:
    """Check how many classes you can skip (or must attend) relative to threshold (default 80%)."""
    if not is_logged_in():
        return "Not logged in. Use erp_login first."
    try:
        records = _get_attendance_cached()
        match = [r for r in records if r["code"].lower() == subject_code.lower()]
        if not match:
            match = [r for r in records if subject_code.lower() in r["name"].lower()]
        if not match:
            return f"Subject '{subject_code}' not found. Use exact code or partial name."

        record = match[0]
        skippable = classes_can_skip(record, threshold=threshold)
        need = classes_to_attend(record, threshold=threshold)

        if record["percentage"] >= threshold:
            return (
                f"{record['name']} ({record['code']})\n"
                f"Attendance: {record['percentage']}% ({record['present']}/{record['total_classes']})\n"
                f"You can skip {skippable} more classes and stay above {threshold}%."
            )
        return (
            f"{record['name']} ({record['code']})\n"
            f"Attendance: {record['percentage']}% ({record['present']}/{record['total_classes']})\n"
            f"WARNING: Below {threshold}%! You need to attend {need} more classes to recover."
        )
    except Exception as e:
        return f"Error: {e}"


@mcp.tool()
def recommend_electives_tool(elective_type: str = "breadth") -> str:
    """Recommend electives based on your grade history and strengths.
    Types: 'breadth', 'depth', 'open'"""
    if not is_logged_in():
        return "Not logged in. Use erp_login first."
    try:
        grades = _get_grades_cached()
        try:
            available = fetch_available_electives(elective_type)
        except Exception:
            available = None

        recs = recommend_electives(grades, available)
        if not recs:
            return "Could not generate recommendations. Try after fetching grades."
        return json.dumps(recs, indent=2)
    except Exception as e:
        return f"Error: {e}"


@mcp.tool()
def get_strengths_weaknesses() -> str:
    """Find your strongest and weakest subjects based on grades."""
    if not is_logged_in():
        return "Not logged in. Use erp_login first."
    try:
        grades = _get_grades_cached()
        result = find_strong_weak_subjects(grades)
        return json.dumps(result, indent=2)
    except Exception as e:
        return f"Error: {e}"


@mcp.tool()
def get_department_performance() -> str:
    """See your average performance grouped by department (CS, MA, EE, etc.)."""
    if not is_logged_in():
        return "Not logged in. Use erp_login first."
    try:
        grades = _get_grades_cached()
        strengths = analyze_strengths(grades)
        summary = {
            dept: {"avg_gpa": data["avg_gpa"], "subjects_taken": len(data["subjects"])}
            for dept, data in sorted(
                strengths.items(), key=lambda x: x[1]["avg_gpa"], reverse=True
            )
        }
        return json.dumps(summary, indent=2)
    except Exception as e:
        return f"Error: {e}"


@mcp.tool()
def get_placement_notices(keyword: str = "") -> str:
    """Get placement/internship notices from CDC. Optionally filter by keyword.
    Example: 'SDE', 'Google', 'internship'"""
    if not is_logged_in():
        return "Not logged in. Use erp_login first."
    try:
        notices = _get_cached("placement_notices", fetch_placement_notices, ttl=300)
        if not notices:
            return "No placement notices found."

        if keyword:
            notices = filter_notices(notices, keyword)
            if not notices:
                return f"No notices matching '{keyword}'."

        return json.dumps(notices[:20], indent=2)
    except Exception as e:
        return f"Error: {e}"


@mcp.tool()
def get_notice_detail(notice_url: str) -> str:
    """Get full details of a specific placement notice on erp.iitkgp.ac.in."""
    if not is_logged_in():
        return "Not logged in. Use erp_login first."
    try:
        detail = fetch_notice_detail(notice_url)
        if not detail:
            return "Could not fetch notice details."
        return detail
    except Exception as e:
        return f"Error: {e}"


@mcp.tool()
def get_timetable(day: str = "") -> str:
    """Get your timetable. Pass a day like 'Monday' to filter, or leave empty for full week."""
    if not is_logged_in():
        return "Not logged in. Use erp_login first."
    try:
        tt = _get_timetable_cached()
        if not tt:
            return "No timetable data found."

        if day:
            tt = get_day_schedule(tt, day)
            if not tt:
                return f"No classes on {day}."

        return json.dumps(tt, indent=2)
    except Exception as e:
        return f"Error: {e}"


@mcp.tool()
def get_today_classes() -> str:
    """Get today's class schedule."""
    if not is_logged_in():
        return "Not logged in. Use erp_login first."
    try:
        tt = _get_timetable_cached()
        today = get_today_schedule(tt)
        if not today:
            return "No classes today!"
        return json.dumps(today, indent=2)
    except Exception as e:
        return f"Error: {e}"


@mcp.tool()
def where_is_prof(prof_name: str) -> str:
    """Find where a professor is based on timetable data.
    Pass partial name like 'sharma' or 'Prof Kumar'."""
    if not is_logged_in():
        return "Not logged in. Use erp_login first."
    try:
        tt = _get_timetable_cached()
        classes = find_prof_classes(tt, prof_name)
        if not classes:
            return f"No classes found for '{prof_name}' in your timetable."
        return json.dumps(classes, indent=2)
    except Exception as e:
        return f"Error: {e}"


@mcp.tool()
def export_timetable_ics(semester_start: str = "") -> str:
    """Export timetable as ICS (calendar) format. Optionally pass semester start date (YYYY-MM-DD).
    You can import the output into Google Calendar, Apple Calendar, etc."""
    if not is_logged_in():
        return "Not logged in. Use erp_login first."
    try:
        tt = _get_timetable_cached()
        if not tt:
            return "No timetable data found."
        return generate_ics(tt, semester_start)
    except Exception as e:
        return f"Error: {e}"


@mcp.tool()
def browse_erp_page(path: str) -> str:
    """Browse any page on erp.iitkgp.ac.in. Pass a relative path like 'Academic/notices.htm'
    or an https://erp.iitkgp.ac.in URL. Off-origin URLs are blocked."""
    if not is_logged_in():
        return "Not logged in. Use erp_login first."
    try:
        result = browse_page(path)
        return json.dumps(result, indent=2, ensure_ascii=False)
    except Exception as e:
        return f"Error: {e}"


@mcp.tool()
def search_erp_pages(query: str) -> str:
    """Search for ERP pages by keyword. Returns matching page paths.
    Examples: 'grades', 'fee', 'hostel', 'library'"""
    results = search_erp(query)
    if not results:
        return f"No pages matching '{query}'. Try: grades, attendance, timetable, fee, notices, placements, profile, hostel, library, scholarship"
    return json.dumps(results, indent=2)


@mcp.tool()
def get_academic_notices(keyword: str = "") -> str:
    """Get academic notices/announcements. Optionally filter by keyword."""
    if not is_logged_in():
        return "Not logged in. Use erp_login first."
    try:
        notices = _get_cached("academic_notices", fetch_academic_notices, ttl=300)
        if not notices:
            return "No academic notices found."

        if keyword:
            notices = search_notices(notices, keyword)
            if not notices:
                return f"No notices matching '{keyword}'."

        return json.dumps(notices[:20], indent=2)
    except Exception as e:
        return f"Error: {e}"


@mcp.tool()
def get_registered_subjects() -> str:
    """Get all subjects you're currently registered for this semester."""
    if not is_logged_in():
        return "Not logged in. Use erp_login first."
    try:
        subjects = _get_registered_cached()
        if not subjects:
            return "No registered subjects found."
        return json.dumps(subjects, indent=2)
    except Exception as e:
        return f"Error: {e}"


@mcp.tool()
def get_credit_summary_tool() -> str:
    """Get credit summary — total credits and breakdown by type (core, elective, lab, etc.)."""
    if not is_logged_in():
        return "Not logged in. Use erp_login first."
    try:
        subjects = _get_registered_cached()
        summary = get_credit_summary(subjects)
        return json.dumps(summary, indent=2)
    except Exception as e:
        return f"Error: {e}"


@mcp.tool()
def check_slot_conflicts_tool() -> str:
    """Check if any of your registered subjects have slot conflicts."""
    if not is_logged_in():
        return "Not logged in. Use erp_login first."
    try:
        subjects = _get_registered_cached()
        conflicts = check_slot_conflicts(subjects)
        if not conflicts:
            return "No slot conflicts found. Your schedule is clean!"
        return json.dumps(conflicts, indent=2)
    except Exception as e:
        return f"Error: {e}"


@mcp.tool()
def clear_cache() -> str:
    """Clear locally cached ERP data."""
    cache.clear()
    return "Cache cleared."


def main():
    mcp.run(transport="stdio")


if __name__ == "__main__":
    main()
