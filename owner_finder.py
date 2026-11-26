"""Find owners / founders / CEOs / managers named on a business website.
Stdlib only. Looks at visible page text and schema.org JSON-LD. It does NOT scrape LinkedIn or Instagram."""
import html as htmlmod
import json
import re

HONOR = r"(?:Mr|Mrs|Ms|Miss|Dr|Er|Prof|Shri|Smt|Sri|CA|Adv)"
ROLE_PAT = (r"(?:co[- ]?founders?|founders?|co[- ]?owners?|owners?|proprietors?|ceo|chief executive officer|"
            r"managing director|managing partner|chairman|chairperson|president|vice[- ]president|"
            r"executive director|directors?|partners?|principal|general manager|managers?|"
            r"head of [A-Za-z&]+(?: [A-Za-z&]+)?|chief [A-Za-z]+ officer|cto|coo|cfo|cmo)")
ROLE_RE = re.compile(r"\b(?i:" + ROLE_PAT + r")\b")
NAME_PAT = (rf"(?:{HONOR}\.?\s+)?(?:[A-Z]\.\s*){{0,2}}[A-Z][a-z]{{1,20}}(?:\s+[A-Z][a-z]{{1,20}}){{0,3}}")
NAME_FULL = re.compile(NAME_PAT)
SEP = re.compile(r"\s*[,|–—•·:/()]\s*|\s+-\s+")

STOP = set("""our team contact about us meet the read more home services service clinic hospital centre center care dental
group company pvt ltd limited llp inc india welcome why choose get started call now book appointment privacy policy terms
conditions all rights reserved copyright follow share email phone address location working hours years experience best top
quality products product gallery blog news faq testimonials reviews review customers client clients patient patients and
with for of in at on by to from new old free open close closed monday tuesday wednesday thursday friday saturday sunday
january february march april may june july august september october november december owner owners founder founders
ceo manager managers director directors president partner partners head chief officer executive managing general sales
marketing operations support admin office branch store shop restaurant cafe salon spa gym studio academy school institute
solutions technologies tech digital media design designs enterprises enterprise industries traders trading associates
consultants consultancy systems labs foods hotel resort story vision mission values journey message note desk speaks says
words profile details info information enquiry inquiry form name here there today since established leadership management
board members staff people who we are what do learn view see all apply careers career jobs login sign register cart
shipping delivery return refund faq help menu search subscribe newsletter instagram facebook linkedin twitter youtube
whatsapp""".split())


def _rank(role):
    r = role.lower()
    if "vice" in r:
        return 2
    if re.search(r"founder|owner|proprietor|ceo|chief executive|managing|chairm|president|partner|principal", r):
        return 1
    if re.search(r"director|chief|cto|coo|cfo|cmo", r):
        return 2
    if "general manager" in r:
        return 3
    return 4


def _role_label(text):
    seen, out = set(), []
    for m in ROLE_RE.finditer(text):
        w = re.sub(r"\s+", " ", m.group(0).strip())
        w = w.upper() if w.lower() in ("ceo", "cto", "coo", "cfo", "cmo") else w.title().replace(" Of ", " of ")
        w = re.sub(r"(?i)^proprietors?$", "Proprietor", w)
        if w.lower() in ("manager", "director"):  # keep e.g. "Sales Manager"
            pm = re.search(r"([A-Za-z&]+)\s+" + w, text[:m.start() + len(w) + 20], re.I)
            if pm and pm.group(1).lower() not in ("our", "the", "a", "an", "and", "is", "as", "of", "or", "general", "managing", "executive"):
                w = pm.group(1).title() + " " + w
        if w.lower().rstrip("s") not in seen:
            seen.add(w.lower().rstrip("s"))
            out.append(w)
    return ", ".join(out)


def _valid_name(n):
    n = (n or "").strip(" .,-:")
    m = re.match(rf"^({HONOR})\.?\s+(.*)$", n)
    hon, rest = bool(m), (m.group(2) if m else n)
    toks = rest.replace(".", ". ").split()
    words = [t for t in toks if len(t.rstrip(".")) > 1]
    if not words or len(toks) > 5:
        return None
    if any(t.lower().strip(".,") in STOP for t in toks):
        return None
    if len(words) < (1 if hon else 2):
        return None
    return n


def _clean_lines(html):
    html = html[:400000]
    html = re.sub(r"(?is)<(script|style|noscript|svg)\b.*?</\1>", "\n", html)
    html = re.sub(r"(?s)<!--.*?-->", "\n", html)
    text = htmlmod.unescape(re.sub(r"<[^>]+>", "\n", html))
    lines = []
    for ln in text.splitlines():
        ln = re.sub(r"\s+", " ", ln).strip()
        if ln:
            lines.append(ln[:400])
    return lines


def _jsonld(html):
    out = []

    def walk(o, key=""):
        if isinstance(o, list):
            for x in o:
                walk(x, key)
        elif isinstance(o, dict):
            name, job = o.get("name"), o.get("jobTitle") or ""
            is_person = str(o.get("@type", "")).lower() == "person" or key in ("founder", "founders", "owner", "employee", "member")
            if is_person and isinstance(name, str):
                role = _role_label(job) if job else ""
                if not role and key in ("founder", "founders"):
                    role = "Founder"
                elif not role and key == "owner":
                    role = "Owner"
                if role and _valid_name(name):
                    out.append((name.strip(), role, 4))
            for k, v in o.items():
                if isinstance(v, (dict, list)):
                    walk(v, k.lower())

    for m in re.finditer(r'(?is)<script[^>]+application/ld\+json[^>]*>(.*?)</script>', html):
        try:
            walk(json.loads(m.group(1).strip()))
        except Exception:
            pass
    return out


VERB_ROLE = {"founded": "Founder", "started": "Founder", "established": "Founder", "owned": "Owner",
             "run": "Owner", "managed": "Manager", "headed": "Head", "led": "Head", "directed": "Director"}
S1 = re.compile(rf"(?i:(founded|started|established|owned|run|managed|headed|led|directed))\s+(?i:by)\s+({NAME_PAT})")
S2 = re.compile(rf"\b((?i:{ROLE_PAT}))\b[,:]?\s+({NAME_PAT})")
S3 = re.compile(rf"({NAME_PAT}),?\s+(?i:is|serves as|works as|has been)\s+(?i:the|our|a|an)?\s*(?:[A-Za-z&-]+\s+){{0,2}}?\b((?i:{ROLE_PAT}))\b")
S4 = re.compile(rf"(?i:i am|i'm|my name is|this is)\s+({NAME_PAT})")


def _candidates(html):
    c = list(_jsonld(html))
    lines = _clean_lines(html)
    for i, ln in enumerate(lines):
        # A) "Name, Role" / "Role: Name" / "Name - Role" / "Name (Role)"
        if len(ln) <= 120:
            parts = [p.strip() for p in SEP.split(ln) if p.strip()]
            if 2 <= len(parts) <= 5:
                names = [p for p in parts if NAME_FULL.fullmatch(p) and _valid_name(p)]
                roles = [p for p in parts if len(p) <= 50 and ROLE_RE.search(p) and p not in names]
                if len(names) == 1 and roles:
                    c.append((names[0], _role_label(" ".join(roles)), 3))
        # B) sentences
        if len(ln) <= 400:
            for m in S1.finditer(ln):
                if _valid_name(m.group(2)):
                    c.append((m.group(2), VERB_ROLE[m.group(1).lower()], 2))
            for m in S2.finditer(ln):
                if _valid_name(m.group(2)):
                    c.append((m.group(2), _role_label(m.group(1)), 2))
            for m in S3.finditer(ln):
                if _valid_name(m.group(1)):
                    c.append((m.group(1), _role_label(m.group(2)), 2))
            for m in S4.finditer(ln):
                if _valid_name(m.group(1)) and ROLE_RE.search(ln):
                    c.append((m.group(1), _role_label(ln), 2))
    # C) team cards: name line + role line, in either order. Pick the layout used on the page.
    fwd, rev = [], []
    for i in range(len(lines) - 1):
        ln, nxt = lines[i], lines[i + 1]
        if len(ln) <= 45 and NAME_FULL.fullmatch(ln) and _valid_name(ln) and len(nxt) <= 50 and ROLE_RE.search(nxt) and not _valid_name(nxt):
            fwd.append((ln, _role_label(nxt), 2))
        if len(ln) <= 40 and ROLE_RE.search(ln) and not _valid_name(ln) and len(nxt) <= 45 and NAME_FULL.fullmatch(nxt) and _valid_name(nxt):
            rev.append((nxt, _role_label(ln), 1))
    c += fwd if len(fwd) >= len(rev) else rev
    return [x for x in c if x[1]]


def _linkedin_slug_name(hrefs):
    for h in hrefs:
        m = re.search(r"linkedin\.com/in/([A-Za-z-]+?)(?:-[0-9a-z]{6,})?/?(?:[?#]|$)", h)
        if m:
            words = [w for w in m.group(1).split("-") if w]
            if 2 <= len(words) <= 3 and all(w.isalpha() and len(w) >= 2 for w in words):
                return " ".join(w.capitalize() for w in words)
    return ""


def find_decision_makers(pages_html, hrefs=(), limit=3):
    """Returns e.g. 'Ravi Sharma (Founder, CEO); Anita Rao (Manager)' or ''."""
    cands = []
    for html in pages_html:
        try:
            cands += _candidates(html or "")
        except Exception:
            continue
    merged = {}
    for order, (name, role, conf) in enumerate(cands):
        key = re.sub(rf"^{HONOR}\.?\s+", "", name.strip()).lower()
        e = merged.setdefault(key, {"name": name.strip(), "roles": [], "conf": 0, "rank": 9, "order": order})
        for r in [x.strip() for x in role.split(",") if x.strip()]:
            if r.lower() not in [z.lower() for z in e["roles"]]:
                e["roles"].append(r)
        e["conf"] = max(e["conf"], conf)
        e["rank"] = min(e["rank"], _rank(role))
        if len(name) > len(e["name"]):
            e["name"] = name.strip()
    keys = list(merged)
    for k in keys:  # drop "Ravi" if "Ravi Sharma" exists
        toks = set(k.split())
        if any(o != k and toks < set(o.split()) for o in keys):
            merged.pop(k, None)
    ranked = sorted(merged.values(), key=lambda e: (e["rank"], -e["conf"], e["order"]))[:limit]
    if ranked:
        return "; ".join(f"{e['name']} ({', '.join(sorted(e['roles'], key=_rank)[:2])})" for e in ranked)
    nm = _linkedin_slug_name(hrefs)
    return f"{nm} (LinkedIn profile linked on site)" if nm else ""
