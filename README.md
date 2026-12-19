# iitkgp-erp-mcp

MCP server for IIT Kharagpur ERP. Query your grades, CGPA, attendance, timetable, placements, registration, and notices through any AI agent.

Works with: **Claude Code, Claude Desktop, Cursor, Cline, Continue, Zed, custom agents** — anything that speaks MCP (`mcp` v1 and v2).

## Install

```bash
pip install iitkgp-erp-mcp
```

Optional Playwright extra (only if you plan to extend JS-heavy page scraping):

```bash
pip install "iitkgp-erp-mcp[browser]"
```

## Setup

```bash
iitkgp-erp-setup
```

This stores your roll number, password, and optional security question answers in your OS keychain (via `keyring`). OTPs are **never** stored.

## Usage

Add to your MCP client config (`.mcp.json`, `mcp_servers.json`, etc.):

```json
{
  "mcpServers": {
    "iitkgp-erp": {
      "command": "iitkgp-erp-mcp"
    }
  }
}
```

### Live OTP Login Flow

Because MCP communicates over `stdio`, the server cannot block on `input()`. Login uses a two-step in-memory flow built on `iitkgp-erp-login`'s low-level API (`get_sessiontoken`, `get_secret_question`, `get_login_details`, `request_otp`, `signin`):

1. Call `erp_login()` (optionally passing `security_answer` if not stored in your OS keychain) to request an OTP email. Pending login state is kept in memory for 5 minutes.
2. Call `erp_login(otp="<code from email>")` to finish signing in. The OTP is removed from memory immediately after the sign-in call completes or fails, and is never written to disk, cache, `.env`, or keychain.

> **Security note on LLM context:** Even though this server never stores OTPs, passing an OTP as an MCP tool argument means the MCP client and LLM see it in the conversation transcript. Keep that in mind on shared/logged sessions.

## Available Tools (28)

### Auth
| Tool | Description |
|------|-------------|
| `erp_login` | Two-step live OTP login (request OTP, then submit OTP in memory) |
| `erp_logout` | End session and wipe in-memory pending login state |

### Grades & GPA
| Tool | Description |
|------|-------------|
| `get_grades` | Fetch grades (all or specific semester) |
| `get_cgpa` | Current CGPA |
| `get_sgpa` | SGPA for a semester |
| `get_cgpa_trend_tool` | Semester-wise CGPA/SGPA progression |
| `compare_subjects_tool` | Compare across subjects (code or partial name) |
| `what_if_cgpa_tool` | Projected CGPA calculator |
| `get_grade_distribution_tool` | Grade breakdown (EX/A/B/C/D/P/F counts) |

### Attendance
| Tool | Description |
|------|-------------|
| `get_attendance` | All subjects with attendance % |
| `get_attendance_alerts` | Subjects below threshold (default 80%) |
| `can_i_skip` | Classes you can safely skip or must attend for threshold |

### Elective Recommender
| Tool | Description |
|------|-------------|
| `recommend_electives_tool` | Suggests electives based on your grade patterns |
| `get_strengths_weaknesses` | Your top 5 strongest and weakest subjects |
| `get_department_performance` | Average GPA by department |

### Timetable & Schedule
| Tool | Description |
|------|-------------|
| `get_timetable` | Full week or specific day schedule |
| `get_today_classes` | Today's classes |
| `where_is_prof` | Find a professor's classes via timetable |
| `export_timetable_ics` | Export RFC 5545 ICS calendar file (`UID`, `DTSTAMP`, escaped fields) |

### Registration
| Tool | Description |
|------|-------------|
| `get_registered_subjects` | Currently registered subjects |
| `get_credit_summary_tool` | Total credits and breakdown by type |
| `check_slot_conflicts_tool` | Detect overlapping timetable slots |

### Placements & Notices
| Tool | Description |
|------|-------------|
| `get_placement_notices` | CDC notices, filterable by keyword |
| `get_notice_detail` | Full text of a placement notice on `erp.iitkgp.ac.in` |
| `get_academic_notices` | Academic announcements, filterable by keyword |

### Explorer
| Tool | Description |
|------|-------------|
| `browse_erp_page` | Navigate pages restricted to `https://erp.iitkgp.ac.in` |
| `search_erp_pages` | Find common ERP page paths by keyword |

### Utility
| Tool | Description |
|------|-------------|
| `clear_cache` | Clear locally cached ERP responses |

## Security

- Credentials (and optional security question answers) stored in OS keychain via `keyring` (or local `.env`, gitignored)
- OTPs entered live, held only in memory for the `signin()` call, wiped in `finally`, and never written to disk, cache, `.env`, or keychain
- `browse_erp_page` and `get_notice_detail` enforce an `https://erp.iitkgp.ac.in` origin allowlist so authenticated session cookies cannot leak to off-origin URLs
- Cache keys are validated against `^[A-Za-z0-9_-]+$` to prevent path traversal
- Every HTTP request uses a 20-second default timeout via a `requests.Session` subclass

## Architecture

```
AI Agent ←→ MCP Protocol (stdio) ←→ iitkgp-erp-mcp server
                                          │
                                          ├── auth/login.py (2-step live OTP via iitkgp-erp-login)
                                          ├── auth/credentials.py (OS keychain / .env)
                                          ├── utils/urls.py (https://erp.iitkgp.ac.in allowlist)
                                          ├── utils/cache.py (TTL JSON cache, key-validated)
                                          └── scrapers/ (requests + BeautifulSoup)
                                          │
                                          ▼
                                    erp.iitkgp.ac.in
```

## Grading Scale

| Grade | Points |
|-------|--------|
| EX | 10 |
| A | 9 |
| B | 8 |
| C | 7 |
| D | 6 |
| P | 5 |
| F | 0 |

## Development & Tests

```bash
pip install -e ".[dev]"
pytest
```

> **Note on live ERP HTML:** Login (two-step live OTP), `session_alive`, dynamic menu discovery (`getModules.htm` / `getMenus.htm`), and endpoint paths (`studentPerformenceUG.htm`, `studentAttendanceReport.htm`, `student_timetable.jsp`, `studentRegCardMain.jsp`, `breadthListView.htm`, `TrainingPlacementSSO/Notice.jsp`) have been verified against live `erp.iitkgp.ac.in`. Pages using AJAX/jqGrid tables (e.g. CDC `Notice.jsp`, `breadthListView.htm`) may need additional AJAX parsing for row contents, and inner HTML parsers are tested offline with fixtures.

## License

MIT
