# SkillBridge
**Employee Skill Gap Analysis and Training Evaluation Management System**

A locally runnable, database-backed HR development application. Identify gaps. Develop talent. Measure growth.

## Quick start (Windows)
1. Extract the entire ZIP to a folder. Install Python 3.10+ (select **Add Python to PATH**).
2. Double-click `start_windows.bat`. It installs the two report libraries, then runs the local server. If the browser opens before the server is ready, refresh.
3. Open http://localhost:8000 in Chrome/Edge. Keep the terminal open while using the website.
4. Click **Get started** and choose a demo role, or enter the credentials below. Click Sign in.

## Manual installation (Windows, macOS, Linux)
```sh
python -m pip install -r requirements.txt
python server.py
```
On macOS/Linux, `python3` may be required. Use `./start_mac_linux.sh` to create a virtual environment and run. The website listens only on localhost; it does not need a cloud account or paid API. To run on a different port, set `PORT` before starting. The first launch creates `skillbridge.db` and seeds fictional demo records. Subsequent launches preserve data. To reset the demo, stop the server, back up and remove `skillbridge.db`, then restart.

## Development-only demo logins
| Role | Name | Email | Password |
|---|---|---|---|
| HR Admin | Faaiz | faaiz@skillbridge.example | Faaiz@2026! |
| Manager | Mustafa Tariq | mustafa.tariq@skillbridge.example | Mustafa@2026! |
| Employee | Sohaib Khan | sohaib.khan@skillbridge.example | Sohaib@2026! |

Do not use these credentials or real personnel information on a public server. This package is intentionally a local demonstration, not a production deployment.

## Updating an existing local database
If upgrading from the previous demo, stop the server, copy your existing `skillbridge.db` into this updated project folder (keep a separate backup), and run `python3 update_demo_accounts.py` before starting. It updates only the three original demo accounts, resets their demo passwords, invalidates their existing sessions, and preserves linked assessments and training records. Fresh installations do not need this command.

## Demo walkthrough
- Sign in as Employee (Sohaib Khan). Open **Skill gaps**: Java requirement 90, approved score 60, 30-point High gap. Inspect Recommendations and the existing pending Java request in Training requests.
- Sign out and log in as Manager. Under Training requests approve the Java request; this creates an assignment and notification.
- Log in as Employee and open My training → Java Fundamentals. Take the 20-question pre-assessment, complete all three lessons, then take the post-assessment. 9/20 gives 45%; 16/20 gives 80%. Passing requires at least 80%. Repeat module completion cannot inflate progress.
- Submit Level 1 feedback. Level 2 compares the recorded pre/post scores; Level 3 and 4 are available to the manager after the seven-day observation period. An older completed Communication assignment is seeded so the observation-period evaluation can be demonstrated immediately without altering the system clock.
- Submit a new skill assessment, then switch to Manager to approve the updated Java rating of 85; the gap becomes 5. Training completion alone does not increase approved proficiency.
- HR Admin can manage data and export the skill-gap report as CSV, XLSX or PDF. The search and priority filters are passed to the export endpoint.

## Technology and architecture
Python 3 standard-library HTTP server, SQLite relational database, HTML/CSS/JavaScript, server-side calculations and scoped access; openpyxl and ReportLab for exports. This lightweight alternative to Next.js/PostgreSQL was chosen to make the project runnable without Node tooling or a separate database service. `schema.sql` initializes tables and constraints, `seed.py` creates fictional records, `server.py` implements APIs and business logic, `exports.py` creates reports, `static/` contains the responsive interface. `test_skillbridge.py` exercises the core business workflow against temporary databases.

## Verification
Run `python -m unittest -v test_skillbridge`. Six automated tests cover gap boundaries, password hashing and scoped access, the assessment/approval/training/evaluation workflow including 45→80 learning gain and 30→5 skill gap, and three file export signatures. `node --check static/app.js` verifies JavaScript syntax (Node optional). Browser direct navigation was blocked by the authoring environment; visual rendering and page navigation were checked in an offline browser harness with actual database API snapshots. HTTP login/state requests were checked independently for each role. A fully deployed end-to-end browser test has not been performed.

## Security and limits
Passwords use salted scrypt; sessions use randomly generated server-side tokens and HttpOnly, SameSite cookies. Protected requests require authentication, write actions enforce role/scope checks, database queries are parameterized, and cross-origin JSON mutations are rejected. This is not security-audited or production-hardened. For production use, replace demo seeding and accounts, deploy behind an HTTPS reverse proxy with a production WSGI/ASGI server, add CSRF tokens, rate limiting, secure invitation/password recovery/email delivery, stronger validation and audit controls, scheduled reminders, backups, and privacy/retention procedures. Do not expose the supplied development HTTP server publicly. PostgreSQL/Prisma, React/TypeScript/Next.js, deployment, all requested granular charts/report types, multi-skill course mapping, complete versioned assessment definitions, accessibility certification, notification scheduling, and exhaustive visual/end-to-end/security testing are not implemented. See `REQUIREMENTS.md` for scope.
