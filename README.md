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


## AI Council

The AI Council tab automatically queues recorded blockers. Each distinct blocker
gets up to four rounds, with four advisory roles running concurrently: Investigator, Fixer, Tester, and Verifier.
They review the dashboard's recorded evidence through local Ollama and have no
shell or tool access. The default model is `gemma4-local:12b-it-qat`. When the
model is unavailable, runs stay queued. Findings and round counts persist in
SQLite across restarts.

Investigations work without additional configuration. To enable isolated fixes,
create a local `.council.json` in the Mission Control checkout before starting
the server. Generate a private operator key with
`python -c "import secrets; print(secrets.token_urlsafe(32))"`.

```json
{
  "operator_key": "paste-your-generated-private-operator-key-here",
  "model": "gemma4-local:12b-it-qat",
  "projects": {
    "owner/repository": {
      "checkout": "C:/path/to/local/repository",
      "paths": ["src/example.py"]
    }
  }
}
```

Use the repository slug shown on the dashboard. The local checkout's GitHub
`origin` must match that slug. Add only the files you want the Council to draft
against. After an investigation, enter the operator key and those paths, then
draft and review the exact diff. Approving it creates a local commit on a
`council/*` branch in a separate checkout under `.council-checkouts/`. The
receipt includes the base and candidate commit and the static Git check. Record
the test command and outcome against that candidate commit after testing it.

Merges, deployments, external submissions and spending stay with their
existing approval and execution procedures. The Council does not run candidate
code or mark the tracked project complete.

Run `python -m unittest discover -s tests -v` from the repository root for
the Council tests. They use temporary repositories and databases.
