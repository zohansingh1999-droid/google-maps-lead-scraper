#!/usr/bin/env python3
"""
Google Maps URLs CSV  ->  scraper  ->  Business name, Website, Website chatbot, Instagram, LinkedIn
Step 1: opens each Maps URL -> extracts the business name + website
Step 2: opens that website (home + contact/about) -> extracts Instagram, LinkedIn and checks for a chatbot
"""
import argparse, asyncio, csv, html as htmlmod, os, queue, random, re, sys, threading

import owner_finder
from urllib.parse import parse_qs, unquote, urlencode, urljoin, urlparse, urlunparse

try:
    sys.stdout.reconfigure(encoding="utf-8")
except Exception:
    pass

OUT_COLS = ["Business name", "Website", "Decision maker", "Website chatbot", "Instagram", "LinkedIn"]

BOTS = {
    "Tidio": ["code.tidio.co", "tidiochat", "tidio-chat"],
    "Tawk.to": ["embed.tawk.to"],
    "Intercom": ["widget.intercom.io", "intercomsettings", "js.intercomcdn.com"],
    "Drift": ["js.driftt.com", "drift.load("],
    "Crisp": ["client.crisp.chat", "crisp_website_id"],
    "LiveChat": ["cdn.livechatinc.com", "__lc.license"],
    "HubSpot chat": ["js.usemessages.com", "hubspotconversations"],
    "Zendesk": ["static.zdassets.com", "zopim"],
    "Freshchat": ["wchat.freshchat.com"],
    "Olark": ["static.olark.com"],
    "ManyChat": ["manychat.com"],
    "Botpress": ["cdn.botpress.cloud"],
    "Chatbase": ["chatbase.co"],
    "Voiceflow": ["voiceflow.com"],
    "Landbot": ["landbot.io"],
    "Smartsupp": ["smartsuppchat", "smartsupp.com"],
    "JivoChat": ["code.jivosite.com", "jivosite.com"],
    "Chatra": ["call.chatra.io"],
    "Zoho SalesIQ": ["salesiq.zoho", "zsiqchat"],
    "Kommunicate": ["kommunicate.io"],
    "Collect.chat": ["collect.chat"],
    "Gorgias": ["gorgias.chat"],
    "WATI (WhatsApp)": ["wati.io", "cdn.wati"],
    "Gupshup (WhatsApp)": ["gupshup"],
    "Interakt (WhatsApp)": ["interakt.ai", "interakt.shop"],
    "Respond.io": ["respond.io"],
    "Messenger plugin": ["customerchat", "fb-customerchat"],
}
IG_SKIP = {"p", "reel", "reels", "explore", "accounts", "about", "tv", "stories", "sharer", "share", "sharer.php", "direct"}


def norm_url(u):
    u = (u or "").strip()
    if not u:
        return ""
    return u if re.match(r"^https?://", u, re.I) else "https://" + u


def clean_site(u):
    """Remove Google redirects and utm parameters."""
    try:
        p = urlparse(htmlmod.unescape(u))
        if "google." in p.netloc and p.path == "/url":
            q = parse_qs(p.query).get("q") or parse_qs(p.query).get("url")
            if q:
                return clean_site(q[0])
        qs = [(k, v) for k, v in parse_qs(p.query).items() if not k.lower().startswith("utm_")]
        return urlunparse(p._replace(query=urlencode(qs, doseq=True), fragment=""))
    except Exception:
        return u


def place_key(url):
    """Unique ID of a business (used for duplicate checks)."""
    m = re.search(r"!1s(0x[0-9a-f]+:0x[0-9a-f]+)", url, re.I) or re.search(r"(ChIJ[\w-]{10,})", url)
    return m.group(1) if m else url.split("?")[0]


def site_key(site):
    p = urlparse(norm_url(site))
    return (p.netloc.lower().replace("www.", "") + p.path.rstrip("/")).strip()


def with_hl_en(url):
    p = urlparse(url)
    q = parse_qs(p.query)
    q["hl"] = ["en"]
    return urlunparse(p._replace(query=urlencode(q, doseq=True)))


def name_from_url(url):
    m = re.search(r"/maps/place/([^/@?]+)", url)
    return unquote(m.group(1)).replace("+", " ").strip() if m else ""


def parse_maps_html(html, url):
    """Get (name, website) from the rendered Google Maps page."""
    website = ""
    for tag in re.findall(r"<a\b[^>]*data-item-id=\"authority\"[^>]*>", html or ""):
        m = re.search(r'href="([^"]+)"', tag)
        if m:
            website = clean_site(m.group(1))
            break
    name = ""
    m = re.search(r"<title>(.*?)</title>", html or "", re.S | re.I)
    if m:
        t = htmlmod.unescape(m.group(1)).replace(" - Google Maps", "").strip()
        if t and t.lower() != "google maps":
            name = t
    if not name:
        m = re.search(r"<h1\b[^>]*>(.*?)</h1>", html or "", re.S | re.I)
        if m:
            name = htmlmod.unescape(re.sub(r"<[^>]+>", "", m.group(1))).strip()
    return name or name_from_url(url), website


def get_hrefs(html):
    return [htmlmod.unescape(h) for h in re.findall(r'href\s*=\s*["\']([^"\']+)["\']', html or "", flags=re.I)]


def find_instagram(hrefs):
    for h in hrefs:
        m = re.search(r"instagram\.com/([A-Za-z0-9_.]+)", h, re.I)
        if m and m.group(1).lower() not in IG_SKIP:
            return f"https://www.instagram.com/{m.group(1)}/"
    return ""


def find_linkedin(hrefs):
    found = {}
    for h in hrefs:
        m = re.search(r"linkedin\.com/(company|in|school|showcase)/([^/?#\"'\s]+)", h, re.I)
        if m:
            kind = m.group(1).lower()
            found.setdefault(kind, f"https://www.linkedin.com/{kind}/{m.group(2)}/")
    for kind in ("company", "showcase", "school", "in"):
        if kind in found:
            return found[kind]
    return ""


def detect_bot(html_lower):
    for name, sigs in BOTS.items():
        if any(s in html_lower for s in sigs):
            return name
    return ""


def pick_pages(base, hrefs, k):
    host = urlparse(base).netloc.replace("www.", "")
    scored = []
    for h in hrefs:
        if h.lower().startswith(("mailto:", "tel:", "javascript:", "#")):
            continue
        full = urljoin(base, h).split("#")[0]
        p = urlparse(full)
        if p.netloc.replace("www.", "") != host or full.rstrip("/") == base.rstrip("/"):
            continue
        path = p.path.lower()
        score = (3 if re.search(r"team|leadership|management|founder|owner|people|our-story|about|doctor|staff", path)
                 else 2 if "contact" in path else 1 if re.search(r"reach|connect|touch|location", path) else 0)
        if score and full not in [s[1] for s in scored]:
            scored.append((-score, full))
    scored.sort(key=lambda x: x[0])
    return [u for _, u in scored[:k]]


def link_hrefs(res):
    out = []
    links = getattr(res, "links", None) or {}
    for group in ("internal", "external"):
        for it in links.get(group, []) or []:
            h = it.get("href") if isinstance(it, dict) else str(it)
            if h:
                out.append(h)
    return out


async def crawl_one(crawler, url, cfg, timeout):
    try:
        res = await asyncio.wait_for(crawler.arun(url=url, config=cfg), timeout=timeout)
        if res and res.success and res.html:
            return res
    except Exception:
        pass
    return None


def _total(ctx):
    t = ctx["total"]
    return t() if callable(t) else t


async def process(crawler, idx, maps_url, cfgs, sem, args, ctx):
    stop = ctx["stop"]
    async with sem:
        if stop is not None and stop.is_set():
            return None
        await asyncio.sleep(random.uniform(args.delay_min, args.delay_max))
        if stop is not None and stop.is_set():
            return None
        out = {c: "" for c in OUT_COLS}
        out["Business name"] = name_from_url(maps_url)
        # ---- Step 1: Google Maps page ----
        url = with_hl_en(maps_url)
        res = await crawl_one(crawler, url, cfgs["maps"], args.timeout)
        if not res:  # wait_for fail hua ho to simple retry
            res = await crawl_one(crawler, url, cfgs["maps_plain"], args.timeout)
        site = ""
        if res:
            name, site = parse_maps_html(res.html, maps_url)
            out["Business name"] = name or out["Business name"]
        out["Website"] = site
        # ---- duplicate website? (same website = same lead) ----
        seen_sites = ctx.get("seen_sites")
        if site and seen_sites is not None:
            sk = site_key(site)
            if sk in seen_sites:
                ctx["done"] += 1
                ctx["log"](f"[{ctx['done']}/{_total(ctx)}] {out['Business name'][:34]:34} | DUPLICATE website - skip ({sk})")
                if ctx["on_row"]:
                    ctx["on_row"](idx, None)
                return None
            seen_sites.add(sk)
        # ---- Step 2: business website ----
        if not site:
            out["Website chatbot"] = "No website"
        elif stop is not None and stop.is_set():
            return None
        else:
            base = norm_url(site)
            r1 = await crawl_one(crawler, base, cfgs["site"], args.timeout)
            if not r1 and base.startswith("https://"):
                base = "http://" + base[8:]
                r1 = await crawl_one(crawler, base, cfgs["site"], args.timeout)
            if not r1:
                out["Website chatbot"] = "Site could not be opened"
            else:
                pages = [r1.html]
                hrefs = get_hrefs(r1.html) + link_hrefs(r1)
                for extra in pick_pages(base, hrefs, args.pages):
                    r2 = await crawl_one(crawler, extra, cfgs["site"], args.timeout)
                    if r2:
                        pages.append(r2.html)
                        hrefs += get_hrefs(r2.html) + link_hrefs(r2)
                out["Decision maker"] = owner_finder.find_decision_makers(pages, hrefs)
                bot = detect_bot("\n".join(pages).lower())
                out["Website chatbot"] = f"Yes - {bot}" if bot else "No"
                out["Instagram"] = find_instagram(hrefs)
                out["LinkedIn"] = find_linkedin(hrefs)
        why = reject_reason(out, args)
        if why:
            ctx["done"] += 1
            ctx["rejected"] = ctx.get("rejected", 0) + 1
            ctx["log"](f"[{ctx['done']}/{_total(ctx)}] {out['Business name'][:34]:34} | ✖ REJECT - {why}")
            if ctx["on_row"]:
                ctx["on_row"](idx, None)
            return None
        ctx["done"] += 1
        ctx["log"](f"[{ctx['done']}/{_total(ctx)}] {out['Business name'][:34]:34} | site:{'Y' if out['Website'] else '-'} "
                   f"IG:{'Y' if out['Instagram'] else '-'} LI:{'Y' if out['LinkedIn'] else '-'} Bot:{out['Website chatbot']}")
        if ctx["on_row"]:
            ctx["on_row"](idx, out)
        return out


def write_out(path, rows):
    with open(path, "w", newline="", encoding="utf-8-sig") as f:
        w = csv.DictWriter(f, fieldnames=OUT_COLS)
        w.writeheader()
        for r in rows:
            if r:
                w.writerow(r)


LI_COLS = ["Business name", "Website", "Decision maker", "Website chatbot", "LinkedIn"]
IG_COLS = ["Business name", "Website", "Decision maker", "Website chatbot", "Instagram"]
_write_lock = threading.Lock()


def split_paths(out_path):
    stem = os.path.splitext(out_path)[0]
    if stem.endswith("_result"):
        stem = stem[:-7]
    return stem + "_linkedin.csv", stem + "_instagram.csv"


def _write_cols(path, cols, rows):
    with open(path, "w", newline="", encoding="utf-8-sig") as f:
        w = csv.DictWriter(f, fieldnames=cols, extrasaction="ignore")
        w.writeheader()
        for r in rows:
            w.writerow(r)


def write_outputs(out_path, rows, split=False):
    """Main CSV + (if split=True) separate LinkedIn and Instagram CSVs. Website + chatbot are common to all."""
    with _write_lock:
        write_out(out_path, rows)
        if split:
            li_path, ig_path = split_paths(out_path)
            _write_cols(li_path, LI_COLS, [r for r in rows if r.get("LinkedIn")])
            _write_cols(ig_path, IG_COLS, [r for r in rows if r.get("Instagram")])


def reject_reason(out, args):
    """Filter rules. Empty string = keep the lead.
    social_mode: off | any (Instagram OR LinkedIn is enough) | both | instagram | linkedin"""
    ig, li = bool(out.get("Instagram")), bool(out.get("LinkedIn"))
    if getattr(args, "need_website", False) and not out.get("Website"):
        return "no website"
    mode = getattr(args, "social_mode", "") or ""
    need_ig = getattr(args, "need_instagram", False) or mode in ("both", "instagram")
    need_li = getattr(args, "need_linkedin", False) or mode in ("both", "linkedin")
    need_any = getattr(args, "need_social", False) or mode == "any"
    if need_ig and not ig:
        return "no Instagram found"
    if need_li and not li:
        return "no LinkedIn found"
    if need_any and not (ig or li):
        return "neither Instagram nor LinkedIn found"
    if getattr(args, "need_owner", False) and not out.get("Decision maker"):
        return "no decision maker found"
    return ""


def extract_urls(text):
    """Extract Google Maps URLs from text/CSV (works for URLs containing @lat,lng commas)."""
    seen, out = set(), []
    for u in re.findall(r"https?://[^\s\"'<>]+", text or ""):
        u = u.rstrip(",;)")
        ok = ("google." in u and "/maps" in u) or "maps.app.goo.gl" in u or "goo.gl/maps" in u
        k = place_key(u)
        if ok and k not in seen:
            seen.add(k)
            out.append(u)
    return out


def read_urls(path):
    with open(path, encoding="utf-8-sig", errors="ignore") as f:
        return extract_urls(f.read())


async def run_live(q, args, on_row=None, log=print, stop=None, out_path=None, done_ev=None,
                   dedupe_site=True, total_fn=None, split=False, removed=None):
    """Engine. q = queue.Queue of (idx, url). Keeps running while new URLs arrive,
    until stop is set or (queue is empty and done_ev is set)."""
    from crawl4ai import AsyncWebCrawler, BrowserConfig, CrawlerRunConfig, CacheMode
    ms = int(args.timeout * 1000)
    cfgs = {
        "maps": CrawlerRunConfig(cache_mode=CacheMode.BYPASS, page_timeout=ms, wait_until="domcontentloaded",
                                 wait_for="css:[data-item-id]", wait_for_timeout=15000, delay_before_return_html=2.0),
        "maps_plain": CrawlerRunConfig(cache_mode=CacheMode.BYPASS, page_timeout=ms, wait_until="domcontentloaded",
                                       delay_before_return_html=7.0),
        "site": CrawlerRunConfig(cache_mode=CacheMode.BYPASS, page_timeout=ms, wait_until="domcontentloaded",
                                 delay_before_return_html=args.wait),
    }
    ctx = {"done": 0, "log": log, "on_row": on_row, "stop": stop,
           "seen_sites": set() if dedupe_site else None}
    ctx["total"] = total_fn or (lambda: ctx["done"] + q.qsize())
    sem = asyncio.Semaphore(10 ** 6)
    results, attempts = {}, {}

    def flush():
        if out_path:
            rows = [results[k] for k in sorted(results) if not (removed and k in removed)]
            write_outputs(out_path, rows, split)

    async def worker():
        while True:
            if stop is not None and stop.is_set():
                return
            try:
                idx, url = q.get_nowait()
            except queue.Empty:
                if done_ev is None or done_ev.is_set():
                    return
                await asyncio.sleep(0.5)
                continue
            try:
                r = await process(crawler, idx, url, cfgs, sem, args, ctx)
                if r:
                    results[idx] = r
                    flush()
            except Exception as e:
                attempts[idx] = attempts.get(idx, 0) + 1
                log(f"  error ({attempts[idx]}): {e}")
                if attempts[idx] <= 2:
                    q.put((idx, url))
                    await asyncio.sleep(3)
                else:
                    ctx["done"] += 1
                    if on_row:
                        on_row(idx, None)

    async with AsyncWebCrawler(config=BrowserConfig(headless=True, verbose=False)) as crawler:
        await asyncio.gather(*(worker() for _ in range(max(1, args.concurrency))))
    flush()
    return [results[k] for k in sorted(results) if not (removed and k in removed)]


async def run_urls(urls, args, on_row=None, log=print, stop=None, out_path=None, dedupe_site=True,
                   split=False, removed=None):
    """Run a fixed list of URLs (CLI)."""
    q = queue.Queue()
    for i, u in enumerate(urls):
        q.put((i, u))
    ev = threading.Event()
    ev.set()
    return await run_live(q, args, on_row=on_row, log=log, stop=stop, out_path=out_path, done_ev=ev,
                          dedupe_site=dedupe_site, total_fn=lambda: len(urls), split=split, removed=removed)


async def main_async(args):
    try:
        import crawl4ai  # noqa
    except ImportError:
        print("The scraping engine is not installed. Run install.bat first.")
        return
    if not os.path.isfile(args.csv):
        print(f"File not found: {args.csv}")
        print(f"Current folder: {os.getcwd()}")
        print("Tip: give the full path of your CSV, e.g.  py enrich.py \"C:\\Users\\you\\Downloads\\maps_urls.csv\" --social any")
        print("Or just run  py gui.py  and use the Browse button.")
        return
    urls = read_urls(args.csv)
    if not urls:
        print("No Google Maps URLs found in the CSV.")
        return
    if args.limit:
        urls = urls[: args.limit]
    out_path = args.out or os.path.splitext(args.csv)[0] + "_result.csv"
    print(f"{len(urls)} Maps URLs | concurrency={args.concurrency} | output: {out_path}\n")
    await run_urls(urls, args, log=lambda m: print(m, flush=True), out_path=out_path,
                   dedupe_site=not args.keep_duplicate_sites, split=args.split)
    if args.split:
        print("Separate files:", *split_paths(out_path), sep="\n  ")
    print(f"\nDone. File: {out_path}")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("csv", help="CSV of Google Maps URLs (made by the extension)")
    ap.add_argument("--out", help="Output CSV path")
    ap.add_argument("--concurrency", type=int, default=2, help="How many pages at once (default 2; keep it low for Maps)")
    ap.add_argument("--delay-min", type=float, default=2.0, help="Minimum random wait before each URL (sec)")
    ap.add_argument("--delay-max", type=float, default=5.0, help="Maximum random wait before each URL (sec)")
    ap.add_argument("--wait", type=float, default=4.0, help="Extra wait after a website loads (lets chatbot widgets appear)")
    ap.add_argument("--pages", type=int, default=3, help="Extra pages per website such as Contact/About (default 2)")
    ap.add_argument("--timeout", type=int, default=45, help="Timeout per page (sec)")
    ap.add_argument("--limit", type=int, default=0, help="Only the first N URLs (for testing)")
    ap.add_argument("--need-website", action="store_true", help="Skip leads that have no website")
    ap.add_argument("--need-social", action="store_true", help="Same as --social any (keep if Instagram OR LinkedIn is found)")
    ap.add_argument("--need-owner", action="store_true", help="Skip leads where no owner / decision maker is found")
    ap.add_argument("--social", choices=["off", "any", "both", "instagram", "linkedin"], default="off", dest="social_mode",
                    help="Instagram/LinkedIn filter: any = keep if EITHER is found, both = need both, off = no filter")
    ap.add_argument("--need-instagram", action="store_true", help="Instagram required")
    ap.add_argument("--need-linkedin", action="store_true", help="LinkedIn required")
    ap.add_argument("--split", action="store_true", help="Also create separate LinkedIn and Instagram CSVs")
    ap.add_argument("--keep-duplicate-sites", action="store_true", help="Keep rows that share the same website")
    asyncio.run(main_async(ap.parse_args()))


if __name__ == "__main__":
    main()
