from iitkgp_erp_mcp.scrapers import (
    attendance,
    electives,
    grades,
    placements,
    registration,
    timetable,
)


def test_grades_parsing_and_cgpa_logic():
    html = """
    <table>
      <tr><th colspan="4">Semester 2</th></tr>
      <tr><td>CS10001</td><td>Programming</td><td>4</td><td>EX</td></tr>
      <tr><td>MA10001</td><td>Mathematics I</td><td>4.0</td><td>P</td></tr>
      <tr><td>TOTAL</td><td>Summary</td><td>N/A</td><td></td></tr>
      <tr><th colspan="4">Semester 10</th></tr>
      <tr><td>CS40001</td><td>Systems</td><td>4</td><td>F</td></tr>
      <tr><td>HS40001</td><td>Economics</td><td>3</td><td>I</td></tr>
    </table>
    """
    parsed = grades.parse_grades(html)
    assert len(parsed) == 4
    # EX(10)*4 + P(5)*4 + F(0)*4 = 60 / 12 = 5.0 (I is skipped)
    assert grades.calculate_cgpa(parsed) == 5.0
    # Without failed: (40 + 20) / 8 = 7.5
    assert grades.calculate_cgpa(parsed, include_failed=False) == 7.5

    trend = grades.get_cgpa_trend(parsed)
    assert [t["semester"] for t in trend] == ["Semester 2", "Semester 10"]
    assert trend[0]["sgpa"] == 7.5
    assert trend[1]["sgpa"] == 0.0

    assert len(grades.compare_subjects(parsed, ["Programming", "CS40001"])) == 2
    assert grades.grade_distribution(parsed) == {"EX": 1, "P": 1, "F": 1, "I": 1}


def test_attendance_exact_boundary_math():
    # 12/16 = 75%; attending 4 consecutive gives 16/20 = 80.0% exactly (not 5!)
    below = {"code": "EC21001", "name": "Signals", "total_classes": 16, "present": 12, "percentage": 75.0}
    assert attendance.classes_to_attend(below, threshold=80.0) == 4

    # 16/20 = 80.0%; skipping 1 gives 16/21 = 76.2% < 80%
    at_boundary = {"code": "EC21001", "name": "Signals", "total_classes": 20, "present": 16, "percentage": 80.0}
    assert attendance.classes_can_skip(at_boundary, threshold=80.0) == 0

    # 20/20 = 100%; skipping 5 gives 20/25 = 80.0%
    above = {"code": "EC21001", "name": "Signals", "total_classes": 20, "present": 20, "percentage": 100.0}
    assert attendance.classes_can_skip(above, threshold=80.0) == 5


def test_electives_includes_failed_and_orders_weak_worst_first():
    sample = [
        {"code": "CS10001", "name": "PDS", "credits": 4, "grade": "EX"},
        {"code": "CS20001", "name": "Algos", "credits": 4, "grade": "F"},
        {"code": "MA10001", "name": "Math", "credits": 4, "grade": "A"},
        {"code": "EE10001", "name": "Circuits", "credits": 3, "grade": "D"},
    ]
    sw = electives.find_strong_weak_subjects(sample)
    assert sw["strong"][0]["code"] == "CS10001"
    assert sw["weak"][0]["code"] == "CS20001"
    assert sw["weak"][1]["code"] == "EE10001"

    strengths = electives.analyze_strengths(sample)
    # CS avg includes F: (10*4 + 0*4) / 8 = 5.0
    assert strengths["CS"]["avg_gpa"] == 5.0


def test_timetable_ics_rfc5545_and_monday_alignment():
    # Matches the real transposed layout of Acad/student/student_timetable.jsp
    html = """
    <table>
      <tr>
        <th>Day Name</th>
        <th>8:0:AM-8:55:AM</th>
        <th>9:0:AM-9:55:AM</th>
        <th>10:0:AM-10:55:AM</th>
        <th>2:0:PM-2:55:PM</th>
      </tr>
      <tr>
        <td>Mon</td>
        <td colspan="1">CS10001, Prof Sharma<small>NC142</small></td>
        <td colspan="1"></td>
        <td colspan="1"></td>
        <td colspan="1"></td>
      </tr>
      <tr>
        <td>Thur</td>
        <td colspan="1"></td>
        <td colspan="2">MA10001; Algebra<small>NR121</small></td>
        <td colspan="1"></td>
      </tr>
    </table>
    """
    tt = timetable.parse_timetable(html)
    assert len(tt) == 2
    assert tt[0]["day"] == "Monday"
    assert tt[0]["time"] == "08:00-08:55"
    assert tt[1]["day"] == "Thursday"
    assert tt[1]["time"] == "09:00-10:55"
    assert len(timetable.find_prof_classes(tt, "sharma")) == 1

    # 2026-01-07 is a Wednesday; Monday of that week is 2026-01-05, Thursday is 2026-01-08
    ics = timetable.generate_ics(tt, semester_start="2026-01-07")
    assert "UID:" in ics
    assert "DTSTAMP:" in ics
    assert "DTSTART:20260105T080000" in ics
    assert "DTSTART:20260108T090000" in ics
    assert "DTEND:20260108T105500" in ics
    assert r"CS10001\, Prof Sharma" in ics
    assert r"MA10001\; Algebra" in ics


def test_placements_resolves_relative_and_drops_off_origin():
    html = """
    <table>
      <tr><th>Date</th><th>Title</th><th>Company</th><th>Type</th></tr>
      <tr>
        <td>2026-07-01</td>
        <td><a href="NoticeView.jsp?id=42">SDE Role</a></td>
        <td>Acme</td>
        <td>Placement</td>
      </tr>
      <tr>
        <td>2026-07-02</td>
        <td><a href="https://evil.example/x">Sketchy</a></td>
        <td>Evil</td>
        <td>Other</td>
      </tr>
    </table>
    """
    notices = placements.parse_notices(html)
    assert (
        notices[0]["link"]
        == "https://erp.iitkgp.ac.in/TrainingPlacementSSO/NoticeView.jsp?id=42"
    )
    assert notices[1]["link"] == ""


def test_registration_credit_summary_and_conflicts():
    html = """
    <table>
      <tr><th>Code</th><th>Name</th><th>Credits</th><th>Type</th><th>Slot</th><th>Prof</th></tr>
      <tr><td>CS30001</td><td>OS</td><td>4</td><td>Core</td><td>A, B</td><td>X</td></tr>
      <tr><td>CS30002</td><td>Networks</td><td>3.0</td><td>Core</td><td>B</td><td>Y</td></tr>
    </table>
    """
    subjects = registration.parse_registered_subjects(html)
    assert registration.get_credit_summary(subjects)["total"] == 7
    conflicts = registration.check_slot_conflicts(subjects)
    assert len(conflicts) == 1
    assert conflicts[0]["slot"] == "B"
