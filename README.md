# Mission Control
Private local-first dashboard. Run: python app.py. Open http://127.0.0.1:18765. Requires GitHub CLI authentication for read-only PR checks. Database is local and gitignored. Do not expose port 18765 publicly.


## Verification
Run python -m unittest test_app -v while the local server is running.
Local SQLite database is excluded from Git. Daily backup is scheduled at 8:00 AM in Windows Task Scheduler. Startup launcher is installed in the user's Startup folder. This is a single-device local deployment, not internet-hosted production.

