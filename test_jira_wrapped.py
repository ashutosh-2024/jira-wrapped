import datetime as dt
import unittest

import jira_wrapped as jw


def issue(key, created, resolved=None, assignee="me", reporter="me", summary="Fix PnL report", status="done"):
    u = lambda i: i and {"accountId": i, "displayName": {"me": "Alex Rivera"}.get(i, i.title())}
    return {"key": key, "fields": {
        "summary": summary, "status": {"name": "Done" if status == "done" else "To Do", "statusCategory": {"key": status}},
        "assignee": u(assignee), "reporter": u(reporter), "created": created, "resolutiondate": resolved,
        "issuetype": {"name": "Task"}, "priority": {"name": "Medium"}, "project": {"key": "OPS"}}}


ME = {"id": "me", "name": "Alex Rivera"}


class Stats(unittest.TestCase):
    def setUp(self):
        self.s = jw.stats([
            issue("OPS-1", "2026-01-05T10:00:00.000+0000", "2026-01-05T10:00:30.000+0000"),           # 30 s, Monday
            issue("OPS-2", "2026-01-05T10:00:00.000+0000", "2026-01-06T10:00:00.000+0000", reporter="bob"),  # 24 h
            issue("OPS-3", "2024-03-01T10:00:00.000+0000", "2026-03-07T23:00:00.000+0000"),           # old, Sat night
            issue("OPS-4", "2026-02-01T10:00:00.000+0000", status="new", reporter="bob"),             # still open
            issue("OPS-5", "2026-02-02T10:00:00.000+0000", assignee="carol", status="new"),           # I raised for carol
            issue("OPS-6", "2025-12-01T10:00:00.000+0000", "2025-12-02T10:00:00.000+0000"),           # closed last year
        ], ME, 2026, today=dt.date(2026, 12, 5))

    def test_counts(self):
        s = self.s
        self.assertEqual(s["closed"], 3)
        self.assertEqual(s["landed"], 3)          # OPS-1, 2, 4
        self.assertEqual(s["self_pct"], 33)       # only OPS-1 of those
        self.assertEqual(s["open"], 1)
        self.assertEqual(s["median"], 86400)
        self.assertEqual((s["same_day"], s["minute"], s["weekend"], s["night"]), (1, 1, 1, 1))

    def test_people_skip_self(self):
        self.assertEqual(self.s["from_people"], [("Bob", 2)])
        self.assertEqual(self.s["to_people"], [("Carol", 1)])

    def test_moments(self):
        self.assertEqual(self.s["oldest"][0]["key"], "OPS-3")
        self.assertEqual(self.s["fastest"][0]["key"], "OPS-1")
        self.assertEqual(self.s["first"]["key"], "OPS-1")
        self.assertEqual(sorted(self.s["words"]), [("PnL", 5), ("report", 5)])  # "Fix" is a stopword


class Render(unittest.TestCase):
    def test_demo_renders_and_escapes(self):
        raw, me = jw.fake_issues(2026)
        raw[1]["fields"]["summary"] = "<script>alert(1)</script>"
        raw[1]["fields"]["created"] = "2026-01-01T00:00:01.000+0000"  # make it the "first ticket" moment
        page = jw.render(jw.stats(raw, me, 2026))
        self.assertIn("That's a wrap", page)
        self.assertNotIn("<script>", page)
        self.assertIn("&lt;script&gt;", page)


class Paging(unittest.TestCase):
    def test_stops_on_repeated_page(self):
        j = jw.Jira("x.atlassian.net", "t", "a@b.c")
        page = {"issues": [{"key": "A-1"}, {"key": "A-2"}], "nextPageToken": "same", "isLast": False}
        j.call = lambda path, body=None: page  # Jira bug: same token, same page, forever
        self.assertEqual([i["key"] for i in j.search("x")], ["A-1", "A-2"])

    def test_follows_tokens(self):
        j = jw.Jira("x.atlassian.net", "t", "a@b.c")
        pages = {None: {"issues": [{"key": "A-1"}], "nextPageToken": "p2"},
                 "p2": {"issues": [{"key": "A-2"}], "isLast": True}}
        j.call = lambda path, body=None: pages[body.get("nextPageToken")]
        self.assertEqual([i["key"] for i in j.search("x")], ["A-1", "A-2"])

    def test_data_center_startat(self):
        j = jw.Jira("https://jira.corp", "pat")
        j.call = lambda path, body=None: {"issues": [{"key": f"A-{body['startAt']}"}], "total": 3}
        self.assertEqual(len(j.search("x")), 3)
        self.assertEqual(j.auth, "Bearer pat")


if __name__ == "__main__":
    unittest.main()
