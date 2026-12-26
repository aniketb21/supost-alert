import datetime as dt, json, os, re, sys, time, urllib.parse, urllib.request
from pathlib import Path
from zoneinfo import ZoneInfo
from classify import classify

API = "https://supost.com/api/public/listings"
DETAILS = "https://mcp.supost.com/mcp"
STATE = Path(os.environ.get("STATE_FILE") or Path(__file__).with_name("state.json"))
UA = {"User-Agent": "supost-housing-alert/1.0", "Accept": "application/json, text/event-stream", "Content-Type": "application/json"}
LABEL = {"on": "🟢 [On campus]", "near": "🔵 [Near campus]", "unsure": "🟡 [Unsure]"}
SUBLET = re.compile(r"subl(?:et|ease|icens)|room for rent|studio for rent", re.I)
DETAIL_GAP = 1.1  # rate limit is 60/min
DETAIL_TRIES = 3
FAILS_BEFORE_WARNING = 3
SUMMARY_HOUR_UTC = 16  # 8am PST
KEEP_DAYS = 180

def request(url, body=None, tries=3):
    data = json.dumps(body).encode() if body is not None else None
    for n in range(tries):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, data, UA), timeout=30) as f:
                return f.read().decode("utf-8")
        except Exception:
            if n == tries - 1: raise
            time.sleep(5 * (n + 1))

def listings(pages=2, **params):
    out, cursor = [], None
    for _ in range(pages):
        q = dict(params, limit=50, **({"cursor": cursor} if cursor else {}))
        page = json.loads(request(API + "?" + urllib.parse.urlencode(q)))
        out += page["listings"]
        cursor = page.get("next_cursor")
        if not cursor: break
    return out

def description(post_id):
    raw = request(DETAILS, {"jsonrpc": "2.0", "id": 1, "method": "tools/call",
                        "params": {"name": "get_listing", "arguments": {"id": post_id}}}, tries=2)
    m = re.search(r"^data: (.*)$", raw, re.M)
    result = json.loads(m.group(1) if m else raw)["result"]
    if result.get("isError"): raise RuntimeError("get_listing error")
    return json.loads(result["content"][0]["text"]).get("description") or ""

def push(title, message, click=None, priority=4):
    body = {"topic": os.environ["NTFY_TOPIC"], "title": title, "message": message, "priority": priority}
    if click: body["click"] = click
    request(os.environ.get("NTFY_URL", "https://ntfy.sh"), body)

def price(p):
    return f"${p['price']:,.0f}" if p.get("price") else "no price"

def posted(p):
    t = dt.datetime.fromisoformat(p["created_at"]).astimezone(ZoneInfo("America/Los_Angeles"))
    return f"Posted {t:%a %b} {t.day}, {t.hour % 12 or 12}:{t:%M %p} PT"

def alert_text(p, c, body):
    flags = [x for x in (c["gender"], c["pending"] and "marked PENDING",
                         p.get("stanford_verified") and "Stanford-verified poster") if x]
    text = " | ".join([price(p)] + flags) + f"\n{posted(p)}\nWhy: {c['why']}"
    return text + ("\n\n" + body[:500] + ("..." if len(body) > 500 else "") if body else "")

def collect():
    posts = {p["id"]: p for p in listings(pages=2, cat=3)}
    if not posts: raise RuntimeError("Supost returned no housing posts")
    for word in ("sublet", "sublease"):
        for p in listings(pages=1, q=word):
            if p["category"] != "housing" and SUBLET.search(p["title"]): posts.setdefault(p["id"], p)
    return sorted(posts.values(), key=lambda p: p["created_at"])

def run(state, now):
    seen, tries = state["seen"], state["tries"]
    first = not seen
    posts = collect()
    starter = []
    for p in posts:
        key = str(p["id"])
        if key in seen: continue
        c, body = classify(p["title"]), ""
        if c["tier"] not in ("wanted", "gone", "nothousing"):
            time.sleep(DETAIL_GAP)
            try:
                body = description(p["id"])
            except Exception as e:
                tries[key] = tries.get(key, 0) + 1
                print("no description yet", key, type(e).__name__)
                if tries[key] < DETAIL_TRIES and not first: continue
            c = classify(p["title"], body)
        if c["tier"] in LABEL:
            if first: starter.append((p, c))
            else: push(f"{LABEL[c['tier']]} {p['title']}"[:200], alert_text(p, c, body), p["url"])
        if not first: seen[key] = [p["created_at"][:10], c["tier"]]
        else: state["_new"][key] = [p["created_at"][:10], c["tier"]]
        tries.pop(key, None)
        print(key, c["tier"])
    if first:
        send_list("Open now", [f"{LABEL[c['tier']]} {price(p)} {p['title'][:90]}\n{posted(p)}\n{p['url']}"
                               for t in LABEL for p, c in starter if c["tier"] == t])
        seen.update(state["_new"])
        state["last_summary"] = now.date().isoformat()
    elif state.get("last_summary") != now.date().isoformat() and now.hour >= SUMMARY_HOUR_UTC:
        summary(posts, seen, now)
        state["last_summary"] = now.date().isoformat()

def send_list(name, lines, priority=4):
    chunks, cur = [], ""
    for line in lines or ["Nothing right now."]:
        if len((cur + line).encode()) > 3500: chunks.append(cur); cur = ""
        cur += line + "\n\n"
    chunks.append(cur)
    for i, c in enumerate(chunks, 1):
        push(f"Supost: {name}" + (f" ({i}/{len(chunks)})" if len(chunks) > 1 else ""), c.strip(), priority=priority)

def summary(posts, seen, now):
    since = (now - dt.timedelta(hours=24)).isoformat()
    day = [p for p in posts if p["created_at"] >= since and str(p["id"]) in seen]
    sent = sum(seen[str(p["id"])][1] in LABEL for p in day)
    skipped = [f"[{seen[str(p['id'])][1]}] {p['title'][:90]}\n{posted(p)}\n{p['url']}" for p in day if seen[str(p["id"])][1] not in LABEL]
    send_list("daily check-in", [f"Working. Last 24h: {sent} sent, {len(skipped)} skipped." + (" Skipped:" if skipped else "")] + skipped, 3)

def main():
    state = json.loads(STATE.read_text("utf-8")) if STATE.exists() else {}
    for k, v in (("seen", {}), ("tries", {}), ("fails", 0)): state.setdefault(k, v)
    state["_new"] = {}
    now, code = dt.datetime.now(dt.timezone.utc), 0
    try:
        run(state, now)
        if state["fails"] >= FAILS_BEFORE_WARNING: push("Supost alert is working again", "Checks have resumed.")
        state["fails"] = 0
    except Exception as e:
        code, state["fails"] = 1, state["fails"] + 1
        print("check failed:", type(e).__name__, getattr(e, "code", ""))
        if state["fails"] == FAILS_BEFORE_WARNING:
            try: push("Supost alert has stopped working", f"{FAILS_BEFORE_WARNING} checks in a row failed ({type(e).__name__}). Check supost.com manually.")
            except Exception: state["fails"] -= 1
    finally:
        state.pop("_new", None)
        cut = (now - dt.timedelta(days=KEEP_DAYS)).date().isoformat()
        state["seen"] = {k: v for k, v in state["seen"].items() if v[0] >= cut}
        STATE.write_text(json.dumps(state, indent=0, sort_keys=True) + "\n", "utf-8")
    return code

if __name__ == "__main__":
    sys.exit(main())
