#!/usr/bin/env python3
"""Jira Wrapped: your year in Jira as a Spotify-Wrapped-style page.

Standard library only. Your data goes from Jira to a local HTML file and nowhere else.
"""
import argparse
import base64
import calendar
import datetime as dt
import html
import json
import os
import random
import re
import statistics
import sys
import urllib.error
import urllib.request
from collections import Counter, defaultdict

FIELDS = ["summary", "status", "assignee", "reporter", "created", "resolutiondate",
          "statuscategorychangedate", "issuetype", "priority", "project"]


# ---------------------------------------------------------------- fetch

class Jira:
    """Cloud: email + API token, /rest/api/3/search/jql. Data Center: PAT, /rest/api/2/search."""

    def __init__(self, site, token, email=None):
        self.base = (site if site.startswith("http") else "https://" + site).rstrip("/")
        self.cloud = bool(email)
        if self.cloud:
            self.auth = "Basic " + base64.b64encode(f"{email}:{token}".encode()).decode()
        else:
            self.auth = "Bearer " + token

    def call(self, path, body=None):
        req = urllib.request.Request(
            self.base + path,
            data=None if body is None else json.dumps(body).encode(),
            headers={"Authorization": self.auth, "Accept": "application/json",
                     "Content-Type": "application/json"})
        try:
            with urllib.request.urlopen(req, timeout=60) as r:
                return json.load(r)
        except urllib.error.HTTPError as e:
            hint = " (check site, email and token)" if e.code in (401, 403) else ""
            sys.exit(f"Jira returned {e.code} for {path}{hint}: {e.read().decode(errors='replace')[:300]}")
        except urllib.error.URLError as e:
            sys.exit(f"Could not reach {self.base}: {e.reason}")

    def myself(self):
        return self.call("/rest/api/3/myself" if self.cloud else "/rest/api/2/myself")

    def search(self, jql):
        out, seen = [], set()
        if not self.cloud:
            while True:
                page = self.call("/rest/api/2/search",
                                 {"jql": jql, "fields": FIELDS, "startAt": len(out), "maxResults": 100})
                issues = page.get("issues", [])
                out += issues
                if not issues or len(out) >= page.get("total", 0):
                    return out
        token = None
        while True:
            body = {"jql": jql, "fields": FIELDS, "maxResults": 100}
            if token:
                body["nextPageToken"] = token
            page = self.call("/rest/api/3/search/jql", body)
            new = [i for i in page.get("issues", []) if i["key"] not in seen]
            # Jira sometimes hands back a token that returns a page we already have; stop instead of looping forever.
            if not new:
                return out
            seen.update(i["key"] for i in new)
            out += new
            print(f"  fetched {len(out)} tickets...", file=sys.stderr)
            token = page.get("nextPageToken")
            if page.get("isLast") or not token:
                return out


def jql_for(year):
    a, b = f'"{year}-01-01"', f'"{year + 1}-01-01"'
    return ("(assignee = currentUser() OR reporter = currentUser()) AND "
            f"((created >= {a} AND created < {b}) OR (resolutiondate >= {a} AND resolutiondate < {b})) "
            "ORDER BY created ASC")


# ---------------------------------------------------------------- shape

def parse_time(s):
    if not s:
        return None
    for f in ("%Y-%m-%dT%H:%M:%S.%f%z", "%Y-%m-%dT%H:%M:%S%z"):
        try:
            return dt.datetime.strptime(s, f)
        except ValueError:
            pass
    return None


def uid(u):
    return u and (u.get("accountId") or u.get("key") or u.get("name"))


def flatten(issue):
    f = issue["fields"]
    status = f.get("status") or {}
    done = (status.get("statusCategory") or {}).get("key") == "done"
    return {
        "key": issue["key"],
        "summary": f.get("summary") or "",
        "status": status.get("name", "?"),
        "done": done,
        "assignee": uid(f.get("assignee")),
        "assignee_name": (f.get("assignee") or {}).get("displayName"),
        "reporter": uid(f.get("reporter")),
        "reporter_name": (f.get("reporter") or {}).get("displayName"),
        "created": parse_time(f.get("created")),
        "resolved": parse_time(f.get("resolutiondate") or f.get("statuscategorychangedate")) if done else None,
        "type": (f.get("issuetype") or {}).get("name", "?"),
        "priority": (f.get("priority") or {}).get("name", "None"),
        "project": (f.get("project") or {}).get("key") or issue["key"].split("-")[0],
    }


# ---------------------------------------------------------------- numbers

STOP = set("""a an the and or for to of in on at by with from into via is are be as it its this that vs not no
new add adding added fix fixed fixes fixing update updated updates updating issue issues bug bugs change changes
create creating created support use using make remove removed need needs should can when after before all per
get set test testing check task story epic based also more speed clean investigate automate migrate
backfill document refactor improve implement enable allow handle""".split())


def top_words(issues, n=10):
    count, casing = Counter(), defaultdict(Counter)
    for i in issues:
        found = set()
        for w in re.findall(r"[A-Za-z][A-Za-z0-9+&]*", i["summary"]):
            lw = w.lower()
            if len(lw) >= 3 and lw not in STOP:
                found.add(lw)
                casing[lw][w] += 1
        count.update(found)  # ponytail: single words only; add bigrams ("corp action") if the list reads too generic
    return [(casing[w].most_common(1)[0][0], c) for w, c in count.most_common(n)]


def human(sec):
    if sec < 60:
        return f"{sec:.0f} seconds"
    if sec < 3600:
        return f"{sec / 60:.0f} min"
    if sec < 72 * 3600:
        return f"{sec / 3600:.0f} h"
    return f"{sec / 86400:.0f} days"


def nice_date(d):
    return f"{d:%b} {d.day}"


def stats(raw_issues, me, year, today=None):
    today = today or dt.date.today()
    issues = [flatten(i) for i in raw_issues]
    mine = [i for i in issues if i["assignee"] == me["id"]]
    closed = [i for i in mine if i["resolved"] and i["resolved"].year == year]
    if not closed:
        sys.exit(f"No tickets closed in {year}. Nothing to wrap (yet).")
    landed = [i for i in mine if i["created"].year == year]
    still_open = [i for i in mine if not i["done"]]
    dur = {i["key"]: (i["resolved"] - i["created"]).total_seconds() for i in closed}

    months = Counter(i["resolved"].month for i in closed)
    days = Counter(i["resolved"].weekday() for i in closed)
    by_date = Counter(i["resolved"].date() for i in closed)
    big_day, big_n = by_date.most_common(1)[0]
    oldest = max(closed, key=lambda i: dur[i["key"]])
    fastest = min(closed, key=lambda i: dur[i["key"]])
    raised_this_year = [i for i in issues if i["created"].year == year]
    prio, prio_n = Counter(i["priority"] for i in mine).most_common(1)[0]

    return {
        "year": year,
        "name": (me["name"] or "you").split()[0],
        "project": Counter(i["project"] for i in mine).most_common(1)[0][0],
        "closed": len(closed),
        "landed": len(landed),
        "self_pct": round(100 * sum(i["reporter"] == me["id"] for i in landed) / max(len(landed), 1)),
        "open": len(still_open),
        "open_by_status": Counter(i["status"] for i in still_open).most_common(),
        "months": [(calendar.month_abbr[m], months[m]) for m in range(1, 13)],
        "month_running": year == today.year,
        "median": statistics.median(dur.values()),
        "same_day": sum(i["resolved"].date() == i["created"].date() for i in closed),
        "minute": sum(d <= 60 for d in dur.values()),
        "weekend": sum(i["resolved"].weekday() >= 5 for i in closed),
        "night": sum(i["resolved"].hour >= 21 or i["resolved"].hour < 6 for i in closed),
        "weekdays": [(calendar.day_abbr[d], days[d]) for d in range(7)],
        "from_people": Counter(i["reporter_name"] for i in landed
                               if i["reporter"] and i["reporter"] != me["id"]).most_common(5),
        "to_people": Counter(i["assignee_name"] for i in raised_this_year if i["reporter"] == me["id"]
                             and i["assignee"] and i["assignee"] != me["id"]).most_common(5),
        "words": top_words(mine),
        "types": Counter(i["type"] for i in mine).most_common(3),
        "prio": prio,
        "prio_pct": round(100 * prio_n / len(mine)),
        "first": min(raised_this_year, key=lambda i: i["created"]),
        "big_day": (big_day, big_n),
        "oldest": (oldest, dur[oldest["key"]]),
        "fastest": (fastest, dur[fastest["key"]]),
    }


# ---------------------------------------------------------------- page

CSS = """
*{box-sizing:border-box;margin:0}
body{background:#0b0b12;color:#f5f5f7;font:16px/1.45 -apple-system,BlinkMacSystemFont,"Segoe UI",Roboto,sans-serif;padding:24px 12px}
main{max-width:560px;margin:auto;display:grid;gap:20px}
section{border-radius:24px;padding:28px;background:#1c1c28}
section:nth-child(6n+1){background:linear-gradient(135deg,#1db954,#0b6e4f)}
section:nth-child(6n+2){background:linear-gradient(135deg,#7b2ff7,#2a0a6b)}
section:nth-child(6n+3){background:linear-gradient(135deg,#ff5f6d,#a8164c)}
section:nth-child(6n+4){background:linear-gradient(135deg,#f7971e,#b3471a)}
section:nth-child(6n+5){background:linear-gradient(135deg,#0ea5e9,#1e3a8a)}
section:nth-child(6n){background:linear-gradient(135deg,#e1306c,#5b2a86)}
h1{font-size:30px;line-height:1.1}h2{font-size:13px;letter-spacing:.12em;text-transform:uppercase;opacity:.75;margin-bottom:6px}
.lead{font-size:22px;font-weight:700;line-height:1.2;margin-bottom:18px}
.big{font-size:96px;font-weight:900;line-height:1;letter-spacing:-.04em}
.stats{display:grid;grid-template-columns:1fr 1fr;gap:16px;margin-top:18px}
.stat b{display:block;font-size:36px;font-weight:800;line-height:1.1}.stat span{font-size:14px;opacity:.85}
.note{font-size:13px;opacity:.7;margin-top:14px}
.bars{display:flex;align-items:flex-end;gap:6px;height:170px}
.bar{flex:1;height:100%;display:flex;flex-direction:column;justify-content:flex-end;align-items:center;font-size:12px}
.bar i{display:block;width:100%;min-height:3px;border-radius:6px 6px 0 0;background:rgba(255,255,255,.35)}
.bar.hi i{background:#fff}.bar b{margin-bottom:4px}.bar span{margin-top:4px;opacity:.8}
ol{list-style:none;padding:0;display:grid;gap:8px;margin-bottom:18px}
li{display:flex;gap:12px;align-items:baseline;font-size:17px}
li em{font-style:normal;font-weight:800;opacity:.6;width:18px}li span{flex:1}li b{font-weight:800}
.chips{display:flex;flex-wrap:wrap;gap:8px}
.chips span{background:rgba(255,255,255,.18);border-radius:999px;padding:6px 14px;font-weight:700}
.chips small{opacity:.7;margin-left:6px}
.moment{border-top:1px solid rgba(255,255,255,.25);padding:14px 0}.moment small{opacity:.7;text-transform:uppercase;font-size:12px;letter-spacing:.1em}
.moment b{display:block;font-size:18px}
"""


def render(s):
    e = html.escape

    def bars(pairs):
        top = max(n for _, n in pairs) or 1
        return '<div class="bars">' + "".join(
            f'<div class="bar{" hi" if n == top else ""}"><b>{n}</b>'
            f'<i style="height:{n / top * 100:.0f}%"></i><span>{l}</span></div>' for l, n in pairs) + "</div>"

    def board(pairs):
        return "<ol>" + "".join(f"<li><em>{k + 1}</em><span>{e(str(name))}</span><b>{n}</b></li>"
                                for k, (name, n) in enumerate(pairs)) + "</ol>"

    def stat(n, label):
        return f'<div class="stat"><b>{n}</b><span>{label}</span></div>'

    y, closed = s["year"], s["closed"]
    best_month = max(s["months"], key=lambda p: p[1])
    best_day = max(s["weekdays"], key=lambda p: p[1])
    weekend_share = sum(n for d, n in s["weekdays"][5:]) / closed
    open_txt = ", ".join(f"{n} {e(st)}" for st, n in s["open_by_status"])
    words = s["words"]
    first, (bd, bn), (old, old_s), (fast, fast_s) = s["first"], s["big_day"], s["oldest"], s["fastest"]
    old_days = old_s / 86400
    old_txt = (f"Over {int(old_days // 365)} year{'s' if old_days >= 730 else ''} in the making."
               if old_days >= 365 else "Patience is a virtue.")

    people = ""
    if s["from_people"] or s["to_people"]:
        head = []
        if s["from_people"]:
            head.append(f"Most tickets came from {e(s['from_people'][0][0])}.")
        if s["to_people"]:
            head.append(f"Most of yours went to {e(s['to_people'][0][0])}.")
        people = f"""<section><h2>Your people</h2><p class="lead">{" ".join(head)}</p>
{"<h2>Raised tickets for you</h2>" + board(s["from_people"]) if s["from_people"] else ""}
{"<h2>You raised tickets for</h2>" + board(s["to_people"]) if s["to_people"] else ""}
<p class="note">Not counting the tickets you raised for yourself.</p></section>"""

    return f"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Jira Wrapped {y} · {e(s["name"])}</title><style>{CSS}</style></head><body><main>

<section><h2>Jira Wrapped {y} · {e(s["name"])}</h2><h1>Ticket by ticket, you shipped a whole year.</h1>
<p class="note" style="margin-top:18px;opacity:.9">Tickets you closed in {y}:</p><div class="big">{closed}</div>
<div class="stats">{stat(s["landed"], "new tickets landed on you this year")}
{stat(f'{s["self_pct"]}%', "of your tickets were ones you raised yourself")}
{stat(s["open"], "still open" + (": " + open_txt if open_txt else ""))}</div></section>

<section><h2>Month by month</h2><p class="lead">{best_month[0]} was your month: {best_month[1]} tickets closed.</p>
{bars(s["months"])}<p class="note">Tickets assigned to you and marked done, by the month they were closed.
{"The year isn't over yet." if s["month_running"] else ""}</p></section>

<section><h2>Your speed</h2><p class="lead">Typically, a ticket of yours was done in {human(s["median"])}.</p>
<div class="big" style="font-size:72px">{human(s["median"])}</div><p class="note">Typical time to close · median, created to done</p>
<div class="stats">{stat(f'{round(100 * s["same_day"] / closed)}%', f'Closed the same day they were opened · {s["same_day"]} tickets')}
{stat(s["minute"], "Opened and closed within a minute · the work came first, the paperwork after")}
{stat(s["weekend"], "Closed on a weekend")}{stat(s["night"], "Closed between 9 PM and 6 AM")}</div></section>

<section><h2>Your week</h2><p class="lead">{calendar.day_name[list(calendar.day_abbr).index(best_day[0])]} is when tickets go to Done.</p>
{bars(s["weekdays"])}<p class="note">Closed tickets by weekday. {"Weekends stayed (mostly) yours." if weekend_share < .05 else "Weekends? What weekends."}</p></section>

{people}

<section><h2>What you worked on</h2><p class="lead">Your year in three words: {", ".join(e(w) for w, _ in words[:3])}.</p>
<div class="chips">{"".join(f"<span>{e(w)}<small>{n}</small></span>" for w, n in words)}</div>
<p class="note">How many of your tickets mention each word in their title.</p></section>

<section><h2>Your tickets</h2><p class="lead">{s["prio_pct"]}% of them stayed at {e(s["prio"])} priority.
{"Everything is medium if you fix it fast enough." if s["prio"].lower() == "medium" else ""}</p>{board(s["types"])}</section>

<section><h2>Moments</h2><p class="lead">The tickets worth remembering.</p>
<div class="moment"><small>{nice_date(first["created"])}</small><b>First ticket of the year: {e(first["key"])}</b>{e(first["summary"])}</div>
<div class="moment"><small>{nice_date(bd)}</small><b>{bn} tickets closed in one day</b>Your biggest clean-up day of the year.</div>
<div class="moment"><small>{nice_date(old["resolved"])}</small><b>Closed {e(old["key"])} after {old_days:.0f} days</b>
"{e(old["summary"])}", opened {nice_date(old["created"])}, {old["created"].year}. {old_txt}</div>
<div class="moment"><small>{nice_date(fast["resolved"])}</small><b>{e(fast["key"])}: open for {human(fast_s)}</b>{e(fast["summary"])}</div></section>

<section><h2>That's a wrap</h2><h1>See you in {e(s["project"])}, {y + 1}.</h1></section>
</main></body></html>
"""


# ---------------------------------------------------------------- demo data

def fake_issues(year, seed=7, n=340):
    """Made-up tickets in Jira's own JSON shape, for --demo and the tests."""
    rnd = random.Random(seed)
    people = [("me", "Alex Rivera")] + [(f"u{k}", nm) for k, nm in enumerate(
        ["Sam Okafor", "Priya Nair", "Jonas Berg", "Mei Tanaka", "Lucas Moreau", "Ana Silva", "Tom Becker"])]
    topics = ["PnL", "risk", "billing", "dashboard", "alerts", "access", "reports", "API", "latency", "export"]
    verbs = ["Speed up", "Clean up", "Investigate", "Automate", "Migrate", "Backfill", "Document", "Refactor"]
    statuses = [("Done", "done")] * 8 + [("To Do", "new"), ("In Progress", "indeterminate"), ("Blocked", "indeterminate")]
    user = lambda p: {"accountId": p[0], "displayName": p[1]}
    tz = dt.timezone(dt.timedelta(hours=5, minutes=30))
    out = []
    for k in range(n):
        created = dt.datetime(year, 1, 2, 9, tzinfo=tz) + dt.timedelta(minutes=rnd.randint(0, 330 * 24 * 60))
        st = rnd.choice(statuses)
        mine_assigned = rnd.random() < .9
        assignee = people[0] if mine_assigned else rnd.choice(people[1:])
        reporter = people[0] if (not mine_assigned or rnd.random() < .65) else rnd.choice(people[1:])
        resolved = None
        if st[1] == "done":
            resolved = created + dt.timedelta(seconds=rnd.choice([rnd.randint(5, 60), rnd.randint(600, 86400),
                                                                   rnd.randint(86400, 20 * 86400)]))
            if resolved.weekday() >= 5 and rnd.random() < .9:
                resolved += dt.timedelta(days=7 - resolved.weekday())
        fmt = lambda t: t and t.strftime("%Y-%m-%dT%H:%M:%S.000%z")
        out.append({"key": f"DEMO-{1000 + k}", "fields": {
            "summary": f"{rnd.choice(verbs)} {rnd.choice(topics)} {rnd.choice(['for EU', 'job', 'page', 'checks'] + [''] * 12)}".strip(),
            "status": {"name": st[0], "statusCategory": {"key": st[1]}},
            "assignee": user(assignee), "reporter": user(reporter),
            "created": fmt(created), "resolutiondate": fmt(resolved),
            "issuetype": {"name": rnd.choice(["Task"] * 14 + ["Story", "Epic"])},
            "priority": {"name": rnd.choice(["Medium"] * 9 + ["High"])},
            "project": {"key": "DEMO"}}})
    # one ancient ticket, closed this year
    out.append({"key": "DEMO-42", "fields": {**out[0]["fields"], "summary": "Option to run recon for EOD positions",
                "created": f"{year - 2}-09-12T10:00:00.000+0530", "resolutiondate": f"{year}-09-11T18:00:00.000+0530",
                "status": {"name": "Done", "statusCategory": {"key": "done"}}, "assignee": user(people[0])}})
    return out, {"id": "me", "name": people[0][1]}


# ---------------------------------------------------------------- cli

def main(argv=None):
    p = argparse.ArgumentParser(description="Your year in Jira, Wrapped. Token goes in the JIRA_API_TOKEN env var.")
    p.add_argument("--site", help="e.g. yourco.atlassian.net (or https://jira.yourco.com for Data Center)")
    p.add_argument("--email", help="your Atlassian email (Cloud). Leave out for Data Center + personal access token")
    p.add_argument("--year", type=int, default=dt.date.today().year)
    p.add_argument("--out", default="wrapped.html")
    p.add_argument("--demo", action="store_true", help="use made-up data, no Jira needed")
    a = p.parse_args(argv)

    if a.demo:
        raw, me = fake_issues(a.year)
    else:
        token = os.environ.get("JIRA_API_TOKEN")
        if not a.site or not token:
            p.error("need --site and the JIRA_API_TOKEN environment variable (or try --demo)")
        jira = Jira(a.site, token, a.email)
        if not a.email:
            print("No --email given: treating this as Jira Data Center with a personal access token.", file=sys.stderr)
        who = jira.myself()
        me = {"id": uid(who), "name": who.get("displayName")}
        print(f"Hi {me['name']}, fetching your {a.year} tickets...", file=sys.stderr)
        raw = jira.search(jql_for(a.year))

    with open(a.out, "w", encoding="utf-8") as f:
        f.write(render(stats(raw, me, a.year)))
    print(f"Done: open {os.path.abspath(a.out)} in your browser.", file=sys.stderr)


if __name__ == "__main__":
    main()
