"""Generate the n8n workflow JSON files in n8n/ (import with `n8n import:workflow --separate --input=n8n`).

Three workflows:
  * Macro monitor - daily    : Tue-Sat 07:00 ET, refresh + alert rules, email only when an alert fires
  * Macro monitor - weekly   : Sat 09:00 ET, refresh + model refits, Claude writes the summary, email
  * Macro monitor - errors   : n8n error workflow, emails when either workflow fails

Weekly summary modes:
  * manual (default): emails the facts plus a ready-to-paste prompt; you paste it into claude.ai
                      (works with a Claude Pro subscription, no API cost)
  * api             : n8n calls the Claude API and emails the finished note (needs an API key + credit)

Credentials are NOT embedded: after import, create an SMTP credential (and, for --llm api, a Header Auth
credential named x-api-key) in n8n and select them in the email / HTTP nodes.

Usage:
    python scripts/build_n8n_workflows.py              # manual mode
    python scripts/build_n8n_workflows.py --llm api    # Claude API mode
"""
import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from src.monitor import WRITING_RULES  # noqa: E402  (one source of truth for the writing rules)

OUT = ROOT / "n8n"
SCRIPTS = ROOT / "scripts"

ERROR_WF_ID = "mm0errorhandler1"
SETTINGS = {"executionOrder": "v1", "timezone": "America/New_York", "errorWorkflow": ERROR_WF_ID}

CLAUDE_MODEL = "claude-opus-5-5"
ANTHROPIC_VERSION = "2026-10-21"
FALLBACK_BETA = "server-side-fallback-2026-07-01"

SYSTEM_PROMPT = "\n".join([
    "You write a short weekly macro note for the person who built this yield-curve and macro regime monitor.",
    "You receive one JSON object of facts the monitor computed for the week.",
    "",
    "Rules:",
    *[f"- {r}" for r in WRITING_RULES],
    "",
    "Output an HTML fragment only, using <h3>, <p>, <ul>, <li> and <b>. No markdown, no code fences, no <html> or <body> tags.",
    "Start with an <h3> one-line headline.",
])


def script_path(script: str) -> str:
    """Absolute path to a scripts/*.cmd file. Under the user profile it is written as %USERPROFILE%\\...
    (n8n runs the command through cmd.exe, which expands it), so the workflow files carry no username."""
    p, home = SCRIPTS / script, Path.home()
    try:
        return "%USERPROFILE%\\" + str(p.relative_to(home))
    except ValueError:
        return str(p)


def node(name, type_, version, params, pos, **extra):
    return {"parameters": params, "name": name, "type": type_, "typeVersion": version,
            "position": pos, "id": name.lower().replace(" ", "-").replace(":", "")[:36], **extra}


def chain(*names):
    return {a: {"main": [[{"node": b, "type": "main", "index": 0}]]} for a, b in zip(names, names[1:])}


def schedule(name, cron, pos):
    return node(name, "n8n-nodes-base.scheduleTrigger", 1.2,
                {"rule": {"interval": [{"field": "cronExpression", "expression": cron}]}}, pos)


def execute(name, script, pos):
    return node(name, "n8n-nodes-base.executeCommand", 1, {"command": f'"{script_path(script)}"'}, pos)


def code(name, js, pos):
    return node(name, "n8n-nodes-base.code", 2, {"jsCode": js}, pos)


def email(name, pos, from_expr, to_expr, subject_expr, html_expr):
    return node(name, "n8n-nodes-base.emailSend", 2.1,
                {"fromEmail": from_expr, "toEmail": to_expr, "subject": subject_expr,
                 "emailFormat": "html", "html": html_expr, "options": {"appendAttribution": False}}, pos)


def workflow(id_, name, nodes, connections, settings=SETTINGS):
    return {"id": id_, "name": name, "active": False, "nodes": nodes, "connections": connections,
            "settings": settings, "pinData": {}, "tags": []}


def daily():
    parse = """// stdout of the Python monitor is a single JSON object
const out = JSON.parse($input.first().json.stdout);
// Alerts fire only on state transitions; nothing to send on a quiet day
if (!out.alert_count) return [];
return [{ json: out }];"""
    nodes = [
        schedule("Tue-Sat 07:00 ET", "0 7 * * 2-6", [0, 0]),
        execute("Run daily pipeline", "run_daily.cmd", [240, 0]),
        code("Parse JSON, keep alerts", parse, [480, 0]),
        email("Email alerts", [720, 0], "={{ $json.email.from }}", "={{ $json.email.to }}",
              "={{ $json.subject }}", "={{ $json.html }}"),
    ]
    return workflow("mm0dailyalerts01", "Macro monitor - daily alerts", nodes,
                    chain("Tue-Sat 07:00 ET", "Run daily pipeline", "Parse JSON, keep alerts", "Email alerts"))


def weekly_manual():
    parse = """// The Python monitor builds the whole email: facts table + ready-to-paste Claude prompt
const out = JSON.parse($input.first().json.stdout);
return [{ json: out }];"""
    nodes = [
        schedule("Saturday 09:00 ET", "0 9 * * 6", [0, 0]),
        execute("Run weekly pipeline", "run_weekly.cmd", [240, 0]),
        code("Parse JSON", parse, [480, 0]),
        email("Email facts and prompt", [720, 0], "={{ $json.email.from }}", "={{ $json.email.to }}",
              "={{ $json.subject }}", "={{ $json.html }}"),
    ]
    return workflow("mm0weeklysumm001", "Macro monitor - weekly summary", nodes,
                    chain("Saturday 09:00 ET", "Run weekly pipeline", "Parse JSON", "Email facts and prompt"))


def weekly_api():
    build = f"""const out = JSON.parse($input.first().json.stdout);
const system = {json.dumps(SYSTEM_PROMPT)};
const request = {{
  model: '{CLAUDE_MODEL}',
  max_tokens: 16000,
  output_config: {{ effort: 'medium' }},
  fallbacks: 'default',            // server-side refusal fallback (beta header set on the HTTP node)
  system,
  messages: [{{ role: 'user', content: 'Facts for the week (JSON):\\n' + JSON.stringify(out.facts, null, 2) }}],
}};
return [{{ json: {{ ...out, request }} }}];"""
    assemble = """const resp = $input.first().json;
const prev = $('Build Claude request').first().json;
if (resp.stop_reason === 'refusal') {
  throw new Error('Claude declined the request: ' + JSON.stringify(resp.stop_details || {}));
}
const text = (resp.content || []).filter(b => b.type === 'text').map(b => b.text).join('\\n').trim();
if (!text) throw new Error('Empty response from Claude (stop_reason=' + resp.stop_reason + ')');
const footer = '<p style="font-family:Arial,sans-serif;font-size:11px;color:#777">Narrative written by '
  + resp.model + ' from the numbers in the table, which the monitor computed. '
  + 'Research tool, not investment advice.</p>';
const html = '<div style="font-family:Arial,sans-serif;font-size:14px;line-height:1.5">' + text + '</div>'
  + '<h3 style="font-family:Arial,sans-serif">Key numbers</h3>' + prev.facts_html + footer;
return [{ json: { email: prev.email, subject: prev.subject, html } }];"""
    http = node("Claude: write summary", "n8n-nodes-base.httpRequest", 4.2, {
        "method": "POST",
        "url": "https://api.anthropic.com/v1/messages",
        "authentication": "genericCredentialType",
        "genericAuthType": "httpHeaderAuth",
        "sendHeaders": True,
        "headerParameters": {"parameters": [
            {"name": "anthropic-version", "value": ANTHROPIC_VERSION},
            {"name": "anthropic-beta", "value": FALLBACK_BETA},
            {"name": "content-type", "value": "application/json"},
        ]},
        "sendBody": True,
        "specifyBody": "json",
        "jsonBody": "={{ JSON.stringify($json.request) }}",
        "options": {"timeout": 300000},
    }, [720, 0])
    nodes = [
        schedule("Saturday 09:00 ET", "0 9 * * 6", [0, 0]),
        execute("Run weekly pipeline", "run_weekly.cmd", [240, 0]),
        code("Build Claude request", build, [480, 0]),
        http,
        code("Assemble email", assemble, [960, 0]),
        email("Email weekly summary", [1200, 0], "={{ $json.email.from }}", "={{ $json.email.to }}",
              "={{ $json.subject }}", "={{ $json.html }}"),
    ]
    return workflow("mm0weeklysumm001", "Macro monitor - weekly summary", nodes,
                    chain("Saturday 09:00 ET", "Run weekly pipeline", "Build Claude request",
                          "Claude: write summary", "Assemble email", "Email weekly summary"))


def errors():
    html = ("={{ '<p style=\"font-family:Arial,sans-serif\"><b>Workflow:</b> ' + $json.workflow.name + "
            "'<br><b>Failed node:</b> ' + ($json.execution.lastNodeExecuted || 'n/a') + "
            "'<br><b>Error:</b> ' + (($json.execution.error && $json.execution.error.message) || 'n/a') + "
            "'<br><b>Execution:</b> ' + ($json.execution.url || 'n/a') + "
            "'</p><p style=\"font-family:Arial,sans-serif;font-size:12px\">Python logs: data/monitor.log in the project folder.</p>' }}")
    nodes = [
        node("On workflow error", "n8n-nodes-base.errorTrigger", 1, {}, [0, 0]),
        email("Email failure", [240, 0], "you@gmail.com", "you@gmail.com",
              "={{ '[Macro monitor] FAILED: ' + $json.workflow.name }}", html),
    ]
    return workflow(ERROR_WF_ID, "Macro monitor - error handler", nodes,
                    chain("On workflow error", "Email failure"), settings={"executionOrder": "v1"})


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--llm", choices=["manual", "api"], default="manual")
    args = p.parse_args()
    OUT.mkdir(exist_ok=True)
    weekly = weekly_api() if args.llm == "api" else weekly_manual()
    print(f"weekly summary mode: {args.llm}")
    for wf, fname in ((daily(), "daily_alerts.json"), (weekly, "weekly_summary.json"), (errors(), "error_handler.json")):
        (OUT / fname).write_text(json.dumps(wf, indent=2), encoding="utf-8")
        print(f"wrote n8n/{fname}")


if __name__ == "__main__":
    main()
