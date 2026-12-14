# Phase 6: n8n automation setup

n8n runs locally on Windows (Node.js 24) and orchestrates the Python pipeline:

| Workflow | Schedule (US Eastern) | What it does |
|---|---|---|
| Macro monitor - daily alerts | Tue-Sat 07:00 | `scripts/run_daily.cmd`: incremental FRED + Yahoo refresh, rebuild features, evaluate alert rules. Emails **only when an alert fires**. |
| Macro monitor - weekly summary | Sat 09:00 | `scripts/run_weekly.cmd`: same refresh + refit regimes and recession model, compute the week's facts, email them with a **ready-to-paste Claude prompt**. Paste it into claude.ai and Claude drafts the weekly email. |
| Macro monitor - error handler | on failure | Emails the failed workflow, node and error message. |

Alerts fire on **transitions** only (state kept in the `alert_state` table), so a condition that stays on doesn't email you every day:
10y-3m and 2s10s inversion / un-inversion, credit stress (Baa z > 1), high-yield spread jump (> 1pp in 21 days), VIX ≥ 30,
Sahm rule ≥ 0.5, recession probability ≥ 30%, and (weekly) a change of HMM regime.

## One-time setup

### 1. Email addresses in `.env`
Add to `.env` (see `.env.example`):
```
ALERT_EMAIL_FROM=your.address@gmail.com
ALERT_EMAIL_TO=your.address@gmail.com
```

### 2. Gmail app password
Google Account → Security → turn on 2-Step Verification → **App passwords** → create one named `n8n`.
Copy the 16-character password (it is shown once).

### 3. Weekly note: Claude chat (default) or Claude API (optional)
By default no API key is needed: the Saturday email contains the facts plus a prompt to paste into claude.ai
(a Pro subscription is enough). The same prompt is saved to `reports/weekly/<date>_prompt.md`.

Optional, fully automatic version: run `python scripts/build_n8n_workflows.py --llm api`, re-import the workflows,
create a key in the Claude Console (platform.claude.com → API keys, needs prepaid credit) and a Header Auth credential
(name `x-api-key`). It uses `claude-opus-5-5` at `medium` effort (about $0.05 a week).

### 4. Start n8n
Double-click `scripts/start_n8n.cmd` (keep the window open), then open http://localhost:5678 and create the local owner account.
The script sets `NODES_EXCLUDE=[]`, which re-enables the Execute Command node that n8n 2.x disables by default.

### 5. Create the SMTP credential in n8n (Overview → Credentials → Create)
**SMTP**, named `Gmail SMTP`: host `smtp.gmail.com`, port `465`, SSL/TLS on, user = your Gmail address, password = the app password.

### 6. Attach the credential
Open each workflow and select the SMTP credential in:
- daily: **Email alerts**
- weekly: **Email facts and prompt**
- error handler: **Email failure**. Also replace the placeholder `you@gmail.com` in its From and To fields.

### 7. Test, then activate
- Weekly workflow → **Execute workflow**: takes ~2-3 minutes and should email you the facts and the Claude prompt.
- Daily workflow → **Execute workflow**: on a quiet day it stops after the parse step (no alerts, no email). That's expected.
- Then switch the daily and weekly workflows to **Active / Published**. The error handler doesn't need activating.

### 8. Keep n8n running
Schedules only run while n8n is running. To start it automatically at logon:
```
schtasks /create /tn "n8n macro monitor" /sc onlogon /tr "\"C:\Users\patience\OneDrive\Desktop\Folders\Quant Finance Project 1\scripts\start_n8n.cmd\""
```

## Each Saturday
Open the email, copy the prompt box into a new chat at claude.ai, and Claude drafts the weekly email (subject line + body)
from those numbers only. Tip: create a claude.ai Project for this, so past weeks stay together.

## Files
- `src/monitor.py`: Python entry point (`daily`, `weekly`, `status`); prints one JSON object to stdout, logs to `data/monitor.log`.
- `scripts/build_n8n_workflows.py`: regenerates `n8n/*.json` (the prompt for the weekly note lives here).
- `reports/weekly/<date>_facts.json`: the facts given to Claude each week (audit trail).

## Troubleshooting
- **"Unrecognized node type: executeCommand"**: n8n wasn't started with `scripts/start_n8n.cmd`.
- **Gmail "Username and Password not accepted"**: use the app password, not your normal password.
- **Pipeline errors**: check `data/monitor.log`; run `python -m src.monitor status` to evaluate alerts without changing state.
