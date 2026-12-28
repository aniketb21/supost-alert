import datetime as dt, json, os, tempfile, unittest
from pathlib import Path
import check
from classify import classify

class Classify(unittest.TestCase):
    def test_tiers(self):
        for t, b, want in [
            ("Room in College Terrace, 10 min bike to the Oval", "", "near"),
            ("Private room", "On Yale St, Palo Alto. 10-minute bike to campus", "near"),
            ("10 min bike to Stanford", "", "unsure"), ("Room 1 mile from Stanford", "", "unsure"),
            ("Room in Menlo Park, 7 min bike to campus", "", "out"),
            ("Nice room", "Near Stanford. Convenient access to Caltrain to San Francisco", "unsure"),
            ("Room in Menlo Park or EVGR swap", "", "on"), ("Menlo Park room", "Actually located in EVGR A", "unsure"),
            ("House sublet", "2-car garage with EV charger, in Menlo Park", "out"),
            ("Looking for an On-Campus Sublet (EVGR)", "", "wanted"),
            ("Looking to sublet 1BR/1BA from 4th of July to mid-September in Kennedy", "", "on"),
            ("Now to Dec 26 On-Campus Room available for 800 dollars", "", "on"),
            ("Room in 4B2B Rains Appartment on Campus", "", "on"), ("Dog sitting - EVGR", "", "nothousing"),
            ("Room Available in Family Home Near Stanford", "home on the southwest side of Stanford campus, near Kite Hill. 10-minute bike ride to the centre of campus", "on"),
        ]: self.assertEqual(classify(t, b)["tier"], want, t)

class Format(unittest.TestCase):
    def test_posted_is_pacific(self):
        for utc, want in [("2026-12-26T16:13:58.848+00:00", "Posted Sat Dec 26, 8:13 AM PT"),
                          ("2026-12-26T16:02:39.77+00:00", "Posted Sat Dec 26, 8:02 AM PT"),
                          ("2027-07-02T06:05:00+00:00", "Posted Thu Jul 1, 11:05 PM PT")]:
            self.assertEqual(check.posted({"created_at": utc}), want)

class Entry(unittest.TestCase):
    def test_entry(self):
        p = dict(title="EVGR studio", price=1860, url="https://supost.com/post/x-1", created_at="2026-12-26T16:13:58.848+00:00")
        self.assertEqual(check.entry(p, {"tier": "on", "gender": None}),
                         "🟢 [On campus] $1,860 EVGR studio\nPosted Sat Dec 26, 8:13 AM PT\nhttps://supost.com/post/x-1")

class Run(unittest.TestCase):
    def setUp(self):
        self.sent, self.down, self.nodesc, self.nopush = [], False, False, False
        self.posts = [self.post(1, "EVGR studio"), self.post(2, "Room in Menlo Park")]
        check.STATE = Path(tempfile.mkdtemp()) / "state.json"
        check.DETAIL_GAP = 0
        def listings(pages=2, **k):
            if self.down: raise OSError
            return self.posts if "cat" in k else []
        def desc(i):
            if self.nodesc: raise OSError
            return ""
        def push(t, m, click=None, priority=4):
            if self.nopush: raise OSError
            self.sent.append(m.split("\n")[0] if t == "Supost: New post" else t)
        check.listings, check.description, check.push = listings, desc, push
    def post(self, i, t):
        return dict(id=i, title=t, price=1000, category="housing", url=f"u{i}", created_at=dt.datetime.now(dt.timezone.utc).isoformat(), stanford_verified=True)
    def go(self):
        code = check.main(); s, self.sent[:] = list(self.sent), []
        return code, [x for x in s if "daily" not in x]
    def test_flow(self):
        self.assertEqual(self.go(), (0, ["Supost: Open now"]))
        self.assertEqual(self.go(), (0, []))
        self.posts.append(self.post(3, "Munger room")); self.posts.append(self.post(4, "Looking for housing"))
        self.assertEqual(self.go()[1], ["🟢 [On campus] $1,000 Munger room"])
        self.assertEqual(self.go()[1], [])
    def test_failed_push_is_retried(self):
        self.go(); self.posts.append(self.post(3, "Rains room")); self.nopush = True
        self.assertEqual(self.go()[0], 1); self.nopush = False
        self.assertIn("🟢 [On campus] $1,000 Rains room", self.go()[1])
    def test_missing_description_still_alerts(self):
        self.go(); self.posts.append(self.post(3, "Lovely room")); self.nodesc = True
        self.assertEqual([self.go()[1] for _ in range(4)], [[], [], ["🟡 [Unsure] $1,000 Lovely room"], []])
    def test_outage_warns_once_then_recovers(self):
        self.go(); self.down = True
        self.assertEqual([len(self.go()[1]) for _ in range(5)], [0, 0, 1, 0, 0]); self.down = False
        self.assertEqual(self.go()[1], ["Supost alert is working again"])

if __name__ == "__main__": unittest.main()
