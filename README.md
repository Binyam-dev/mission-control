# Mission Control
Private local-first dashboard. Run: python app.py. Open http://127.0.0.1:18766. Requires GitHub CLI authentication for read-only PR checks. Database is local and gitignored. Do not expose port 18766 publicly.


## Verification
Run python -m unittest test_app -v while the local server is running.
Local SQLite database is excluded from Git. Daily backup is scheduled at 8:00 AM in Windows Task Scheduler. Startup launcher is installed in the user's Startup folder. This is a single-device local deployment, not internet-hosted production.


## Production local deployment
- Local URL: http://127.0.0.1:18766
- Private tailnet HTTPS URL: https://msi.tail97c0ac.ts.net:8443 (requires Tailscale membership; never enable Funnel on port 8443).
- Existing unrelated Tailscale Funnel on the default port 443 forwards to localhost:8000; do not confuse it with Mission Control.
- Scheduled: 08:00 SQLite backup, 08:05 GitHub sync, 08:06 EOL inventory, 08:10 local briefing, 08:20 ChatGPT exception-only briefing.
- Gmail observations: read-only connector automation writes an optional JSON import file and calls ingest_gmail_evidence.py; email and Maryland approval are not independently verified by this app.
- Startup launcher tested manually. Windows reboot and overnight scheduled delivery remain unverified.
- Engineering signoff, app store submission, job applications, and LLC approval remain external processes; do not infer completion from an imported record.

