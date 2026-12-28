import re
I = re.I
RES = (r"evgr|escondido(?: village)?(?: graduate)?|\bEV\b(?! ?(?:charg|car|outlet|plug|parking))|munger|\brains\b|lyman|schwab(?: resid)?"
       r"|kennedy|mirrielees|mcfarland|quillen|hulme|abrams|blackwelder|hoskins|barnes|\bstudios? [1-6]\b"
       r"|crothers|branner|wilbur|stern hall|florence moore|flomo|lagunita|roble\b|toyon|gerhard casper|governor'?s corner|kite hill|pine hill|san juan hill|frenchman'?s|peter coutts|pearce mitchell|olmsted (?:road|rd|terrace)|alvarado row|salvatierra|mayfield ave")
ONPHR = r"on[- ]campus|stanford (?:graduate |grad |student |university )?(?:housing|residences?|dorms?)\b|R&DE|graduate residences?|campus (?:apartment|housing|studio)|(?:on|heart of|(?:north|south|east|west)\w* (?:side|part|end|edge) of)(?: the)? stanford(?: university)? campus"
# near EV, not in EV
PROX = re.compile(r"(?:\bnear(?:by)?|next to|close to|behind|across from|adjacent to|walk(?:ing)?(?: distance)? to|bik(?:e|ing) to|min(?:ute)?s?(?: \w+)? (?:to|from)|\b\d+ ?m to|from|opposite|beside)(?: the)?(?: \w+)?\s*$", I)
NEG = re.compile(r"(?:not|off[- ]campus|isn't|non)\W*(?:\w+\W+)?$", I)
CT_ST = r"(?:stanford|college|oxford|harvard|yale|princeton|cornell|columbia|bowdoin|dartmouth|hanover|williams|wellesley|oberlin|amherst|staunton)"
NEAR = r"college terrace|oak creek|welch r(?:oa)?d|stanford west|\b" + CT_ST + r" (?:st|street|ave|avenue)\b"
ELSE = (r"east palo alto|\bEPA\b|midtown|menlo park|mountain view|sunnyvale|redwood city|los altos|san mateo|san francisco|san carlos|belmont|san jose"
        r"|santa clara|cupertino|atherton|portola|fremont|oakland|berkeley|barron park|ventura|old palo alto|crescent park|professorville|southgate"
        r"|evergreen park|downtown palo alto|south palo alto|palo alto downtown|los angeles|new york|\bSF\b|charleston|san antonio|sheridan ave(?:nue)?|alpine r(?:oa)?d|sacramento|\bin LA\b")
WANT = re.compile(r"^\W*(?:urgent\W+)?(?:looking (?:for|to (?:rent|sublease from|find))|seeking|in search of|searching|wanted|want\b|need|iso\b|housing wanted|sublet wanted)"
                  r"|housing wanted|(?:seeking|needs?|looking for|wants) (?:\w+[- /]*){0,4}(?:housing|accommodation|sublet|sublease|studio|room\b|apartment|place)", I)
OFFER = re.compile(r"(?:looking (?:to|for someone to) (?:sublet|sublease|rent out)|looking for (?:a |an )?(?:\w+ ){0,3}(?:subletter|sublettor|subtenant|sublessee|roommate|housemate|tenant)|roommates? wanted|subtenant wanted|available)", I)
WANTBODY = re.compile(r"\b(?:i(?:'m| am)|we(?:'re| are)|my \w+ and i are)\b[^.!?]{0,120}?\b(?:looking for|seeking|searching for)\b[^.!?]{0,60}\b(?:housing|room|studio|apartment|place|sublet|sublease|accommodation)", I)
WANT2 = re.compile(r"^\W*(?:s[ue]blet for \w+\W*$)|\bwanted (?:jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)|, (?:fe)?male, looking for", I)
GONE = re.compile(r"no longer available|\btaken\b|\brented\b|\bfilled\b|^\W*closed", I)
PEND = re.compile(r"\bpending\b", I)
NOTH = re.compile(r"dog ?sit|cat ?sit|pet ?sit|parking (?:spot|space)|office space|storage|house ?sitter wanted|moving help", I)
FEM = re.compile(r"females?[- ]only|only[- ]females?|wom[ae]n[- ]only|females? (?:roommate|subletter|tenant|housemate|preferred)|girls only|only (?:for )?(?:women|females?)", I)
MAL = re.compile(r"(?<!fe)\bmales?[- ]only|only[- ]males?\b|\bmen[- ]only|\bmale (?:roommate|subletter|tenant|housemate|preferred)", I)

def hits(rx, text):
    loc, prox = [], []
    for m in re.finditer(rx, text, I):
        before = text[max(0, m.start() - 45):m.start()]
        if NEG.search(before): continue
        (prox if PROX.search(before) else loc).append(m.group(0))
    return loc, prox

TRAVEL_TO = re.compile(r"\bmin(?:ute)?s?\b[^.!?\n]{0,25}\bto\b[^.!?\n]{0,80}$", I)
ACCESS_TO = re.compile(r"\b(?:access|commut\w*|shuttles?|caltrain|trains?|bus|trips?)\b[^.!?\n]{0,100}\bto\b[^.!?\n]{0,60}$", I)
IS_AWAY = re.compile(r"^\W*is (?:only |just |about )?(?:a |an )?\d+", I)
# bike/drive times don't count, College Terrace is 10 min away too
def elsewhere(text):
    out = []
    for m in re.finditer(ELSE, text, I):
        b = text[max(0, m.start() - 120):m.start()]
        if PROX.search(b[-45:]) or NEG.search(b) or TRAVEL_TO.search(b) or ACCESS_TO.search(b) or IS_AWAY.search(text[m.end():m.end() + 30]): continue
        out.append(m.group(0))
    return out

def classify(title, body=""):
    text = title + " . " + body
    gender = "women only/preferred" if FEM.search(text) else "men only/preferred" if MAL.search(text) else None
    def r(tier, why): return {"tier": tier, "why": why, "gender": gender, "pending": bool(PEND.search(title))}
    if GONE.search(title): return r("gone", "title says so")
    if NOTH.search(title): return r("nothousing", "title")
    if not OFFER.search(title):
        if WANT.search(title) or WANT2.search(title): return r("wanted", "title")
        if WANTBODY.search(body[:350]) and not OFFER.search(body[:350]): return r("wanted", "description")
    on_t, prox_t = hits(RES + "|" + ONPHR, title)
    on_b, prox_b = hits(RES + "|" + ONPHR, body)
    near_t, _ = hits(NEAR, title); near_b, near_p = hits(NEAR, body)
    else_t = elsewhere(title); else_b = elsewhere(body)
    if on_t: return r("on", on_t[0])
    if near_t: return r("near", near_t[0])
    if else_t and (on_b or near_b): return r("unsure", f"mentions {else_t[0]} and {(on_b or near_b)[0]}")
    if else_t: return r("out", else_t[0])
    if on_b and (near_b or else_b): return r("unsure", f"mentions {on_b[0]} and {(near_b or else_b)[0]}")
    if on_b: return r("on", on_b[0])
    if near_b: return r("near", near_b[0])
    if prox_t or prox_b or near_p: return r("unsure", "near " + (prox_t + prox_b + near_p)[0])
    if else_b: return r("out", else_b[0])
    return r("unsure", "no location I recognise")
