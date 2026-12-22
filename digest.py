"""Render a printable daily digest from state. No model, no scripts, no network."""

import html
import json
import copy

TODAY_CSS = "background:#e9ecf1;color:#182d2a;padding:3px 8px;border-radius:4px;font-weight:600"


def _esc(s):
    return html.escape(str(s), quote=True)


def render(state, today):
    state = copy.deepcopy(state)
    today_s = today.isoformat()

    stories = state.get("stories") or {}
    excluded = {
        fid
        for fid, st in stories.items()
        if st.get("state") in ("Resolved", "Archived")
    }

    # ---- High findings (severity=high, sorted by money_at_risk desc) ----
    high = [f for f in state.get("findings") or []
            if f.get("severity") == "high" and f.get("id") not in excluded]
    high.sort(key=lambda f: -(f.get("money_at_risk") or 0))

    high_rows = ""
    for f in high:
        money = f.get("money_at_risk")
        money_html = f'${money:,.2f}' if money is not None else "—"
        ev = ""
        for e in (f.get("evidence") or []):
            file = _esc(e.get("file", "?"))
            key = _esc(e.get("key", "?"))
            ev += f'<div>{key} <small>{file}</small></div>'
        high_rows += (
            f'<tr><td style="vertical-align:top">{_esc(f.get("title",""))}</td>'
            f'<td>{money_html}</td><td>{ev}</td></tr>\n'
        )

    # ---- Deadlines in next 10 days (days 0..10) plus overdue, skip done ----
    items = state.get("items") or []
    actions = state.get("actions") or {}
    settled = {str(k) for k, v in actions.items() if v.get("action") in ("done", "dismiss")}
    deadlines = [i for i in items
                 if i.get("kind") == "deadline" and i.get("status") != "done" and
                 str(i.get("id")) not in settled]
    deadlines = [d for d in deadlines
                 if (d.get("days") is not None and
                     (d["days"] <= 10 or d["days"] < 0))]

    deadlines.sort(key=lambda d: d.get("due") or "9999")
    dead_rows = ""
    for d in deadlines:
        days = d.get("days")
        due = d.get("due")
        label = "Overdue" if days is not None and days < 0 else "Due"
        dead_rows += (
            f'<tr><td>{_esc(d.get("title",""))}</td>'
            f'<td>{label}</td>'
            f'<td>{due}</td></tr>\n'
        )

    # ---- Emails needing action (category="needs_action") ----
    emails = [{**f["email"], "file": rel} for rel, f in sorted((state.get("files") or {}).items())
              if (f.get("email") or {}).get("category") == "needs_action"]
    emails.sort(key=lambda e: e.get("due") or "9999")

    mail_rows = ""
    for e in (emails or []):
        subj = _esc(e.get("subject") or "No subject")
        fr = _esc(e.get("from") or "unknown")
        due = _esc(e.get("due") or "No date set")
        ask = _esc(e.get("ask") or "No specific action noted")
        mail_rows += (
            f'<div class="mail-entry">'
            f'<p><strong>{subj}</strong> — {fr}</p>'
            f'<p>Due: {due}</p>'
            f'<p>What to do: {ask}</p>'
            f'</div>'
        )

    # ---- What could not be checked ----
    missing = []
    sources = state.get("audit_sources") or {}
    for key, path in sources.items():
        if path is None:
            missing.append(f"Missing export: <code>{_esc(key)}</code>")

    err = state.get("audit_error")
    if err:
        missing.append(f"Audit error: {_esc(err)}")

    missing_files = [
        rel for rel, fi in (state.get("files") or {}).items()
        if fi.get("hash") is None
    ]
    for rel in missing_files:
        missing.append(f"Could not read: {_esc(rel)}")

    missing_html = ""
    if missing:
        missing_html = "".join(f"<li>{m}</li>\n" for m in missing)

    business = _esc(state.get("business") or "Your business")

    return (
        f'<!doctype html><html lang="en"><head><meta charset="utf-8"><title>Daily digest</title>'
        f'<style>'
        f'body {{ font-family: system-ui, sans-serif; max-width: 800px; margin: 2em auto; padding: 0 1em; color: #182d2a; }}'
        f'table {{ border-collapse: collapse; width: 100%; margin: 1em 0; }}'
        f'th, td {{ text-align: left; padding: 6px 8px; border-bottom: 1px solid #e1e7df; }}'
        f'th {{ background: #edf0e7; }}'
        f'.mail-entry {{ border: 1px solid #e1e7df; padding: 10px; margin: 8px 0; border-radius: 4px; }}'
        f'ul {{ padding-left: 1.5em; }}'
        f'</style></head><body>'
        f'<div style="display:flex;justify-content:space-between;align-items:center">'
        f'<h1>{business}</h1>'
        f'<span style="{TODAY_CSS}">{today_s}</span>'
        f'</div>'
        f'<hr>'

        f'<h2>High findings</h2>'
        f'<table><tr><th>Finding</th><th>Money at risk</th><th>Evidence</th></tr>'
        f'{high_rows}'
        f'</table>'

        f'<h2>Deadlines in next 10 days</h2>'
        f'<table><tr><th>Task</th><th>Status</th><th>Due</th></tr>'
        f'{dead_rows}'
        f'</table>'

        f'<h2>Emails needing action</h2>'
        f'{mail_rows or "<p>No emails need action right now.</p>"}'

        f'<h2>What could not be checked</h2>'
        f'{f"<ul>{missing_html}</ul>" if missing_html else "<p>Nothing missed.</p>"}'

        f'<hr>'
        f'<p style="color:#657670;font-size:13px">'
        f'Clearview reads your files. It does not send, pay or change anything.'
        f'</p>'
        f'</body></html>'
    )
