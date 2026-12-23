#!/usr/bin/env python3
"""
StartupOS Market Radar
Collects public India-focused RSS signals, deduplicates and ranks them,
then writes signals.json and a cautious daily_report.json.
No API key or paid service required.
"""
import json
import re
import time
import hashlib
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from html import unescape
from pathlib import Path
from urllib.request import Request, urlopen
import xml.etree.ElementTree as ET

ROOT = Path(__file__).resolve().parent
DATA = ROOT / "data"
DATA.mkdir(exist_ok=True)
MAX_PER_FEED = 12
TIMEOUT = 18

FEEDS = [
    ("SME operations", "https://news.google.com/rss/search?q=India+MSME+small+business+operations+software&hl=en-IN&gl=IN&ceid=IN:en"),
    ("Education businesses", "https://news.google.com/rss/search?q=India+coaching+centre+institute+admissions+fees+management&hl=en-IN&gl=IN&ceid=IN:en"),
    ("Retail operations", "https://news.google.com/rss/search?q=India+small+retailer+inventory+payments+orders+business&hl=en-IN&gl=IN&ceid=IN:en"),
    ("CA and compliance", "https://news.google.com/rss/search?q=India+CA+firm+small+business+GST+compliance+documentation&hl=en-IN&gl=IN&ceid=IN:en"),
    ("Customer follow-up", "https://news.google.com/rss/search?q=India+small+business+customer+enquiry+follow+up+automation&hl=en-IN&gl=IN&ceid=IN:en"),
    ("Healthcare administration", "https://news.google.com/rss/search?q=India+clinic+small+healthcare+administration+software&hl=en-IN&gl=IN&ceid=IN:en"),
    ("Logistics and field services", "https://news.google.com/rss/search?q=India+small+logistics+service+business+operations+software&hl=en-IN&gl=IN&ceid=IN:en"),
    ("AI adoption", "https://news.google.com/rss/search?q=India+MSME+AI+adoption+business+productivity&hl=en-IN&gl=IN&ceid=IN:en"),
]

PAIN_TERMS = {
    "manual_work": ["manual", "paperwork", "spreadsheet", "excel", "data entry", "paper-based"],
    "missed_revenue": ["missed", "lead", "enquiry", "inquiry", "conversion", "follow-up", "customer acquisition"],
    "cost_pressure": ["cost", "expense", "expensive", "payment delay", "cash flow", "margin"],
    "compliance": ["compliance", "gst", "audit", "regulation", "documentation", "filing", "tax"],
    "operations": ["inventory", "stockout", "wastage", "delivery", "workflow", "operations", "supply chain"],
    "digitisation": ["software", "digital", "automation", "platform", "AI", "artificial intelligence"],
}
NOISE_TERMS = ["celebrity", "cricket", "movie", "stock market", "election result", "weather"]

def clean(value):
    value = unescape(re.sub(r"<[^>]+>", " ", value or ""))
    return re.sub(r"\s+", " ", value).strip()

def parse_date(value):
    try:
        dt = parsedate_to_datetime(value)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt.astimezone(timezone.utc)
    except Exception:
        return None

def fetch_feed(topic, url):
    req = Request(url, headers={"User-Agent": "StartupOS-MarketRadar/2.0"})
    with urlopen(req, timeout=TIMEOUT) as response:
        root = ET.fromstring(response.read())
    rows = []
    for node in root.findall(".//item")[:MAX_PER_FEED]:
        title = clean(node.findtext("title"))
        link = clean(node.findtext("link"))
        summary = clean(node.findtext("description"))[:650]
        published = clean(node.findtext("pubDate"))
        if title and link.startswith("http"):
            rows.append({
                "topic": topic, "title": title, "link": link,
                "summary": summary, "published": published,
                "source": "Google News RSS"
            })
    return rows

def analyse(item, now):
    text = (item["title"] + " " + item["summary"] + " " + item["topic"]).lower()
    hits = {k: [w for w in words if w in text] for k, words in PAIN_TERMS.items()}
    hits = {k: v for k, v in hits.items() if v}
    noise = any(w in text for w in NOISE_TERMS)
    published = parse_date(item.get("published", ""))
    age_days = max(0, (now - published).total_seconds() / 86400) if published else None
    freshness = 15 if age_days is not None and age_days <= 3 else 10 if age_days is not None and age_days <= 14 else 5
    relevance = min(35, len(hits) * 7 + min(7, sum(len(v) for v in hits.values())))
    specificity = 10 if any(x in text for x in ["msme", "small business", "coaching", "retailer", "clinic", "ca firm"]) else 4
    score = max(0, min(100, 20 + relevance + specificity + freshness - (20 if noise else 0)))
    item["pain_themes"] = list(hits.keys())
    item["relevance_score"] = score
    item["freshness_days"] = round(age_days, 1) if age_days is not None else None
    item["review_priority"] = "High" if score >= 65 else "Medium" if score >= 45 else "Low"
    item["evidence_type"] = "Public market/news signal — not customer validation"
    return item

def main():
    now = datetime.now(timezone.utc)
    collected, errors = [], []
    for topic, url in FEEDS:
        try:
            collected.extend(fetch_feed(topic, url))
            print(f"OK: {topic}")
        except Exception as exc:
            errors.append({"topic": topic, "error": str(exc)[:220]})
            print(f"FAILED: {topic}: {exc}")
        time.sleep(0.35)

    # De-duplicate by normalized title, retaining the first copy.
    seen, unique = set(), []
    for item in collected:
        key = re.sub(r"[^a-z0-9]+", "", item["title"].lower())
        if key and key not in seen:
            seen.add(key)
            unique.append(analyse(item, now))
    unique.sort(key=lambda x: (x["relevance_score"], x["published"]), reverse=True)
    unique = unique[:100]

    themes = {}
    for item in unique:
        for theme in item["pain_themes"]:
            themes.setdefault(theme, []).append(item)

    theme_labels = {
        "manual_work": "Manual-work reduction",
        "missed_revenue": "Lead and customer follow-up",
        "cost_pressure": "Cost and cash-flow visibility",
        "compliance": "Compliance and documentation",
        "operations": "Inventory and operational control",
        "digitisation": "SME digitisation and automation",
    }
    clusters = []
    for key, rows in sorted(themes.items(), key=lambda pair: len(pair[1]), reverse=True):
        clusters.append({
            "theme": key,
            "label": theme_labels[key],
            "signal_count": len(rows),
            "priority": "Investigate" if len(rows) >= 3 else "Watch",
            "top_signals": [{"title": x["title"], "link": x["link"], "topic": x["topic"]} for x in rows[:3]],
            "interpretation": "A recurring theme in public coverage; this does not establish buyer pain or willingness to pay."
        })

    high = [x for x in unique if x["review_priority"] == "High"][:8]
    report = {
        "generated_at": now.isoformat(),
        "headline": f"{len(unique)} unique public signals reviewed across {len(FEEDS)} India-focused feeds",
        "executive_summary": "This is a screening report, not a market-size study or proof of demand. Use the strongest recurring themes to decide whom to interview next.",
        "top_signals": high,
        "theme_clusters": clusters[:6],
        "recommended_actions": [
            "Choose one theme and one narrow buyer segment; do not build for all small businesses.",
            "Interview 5 actual budget owners. Ask about the last incident, frequency, time or money lost, current workaround and who approves spending.",
            "Look for existing spend, a requested proposal or a paid pilot. Treat compliments and survey interest as weak evidence.",
            "Check at least 5 direct competitors and compare onboarding, pricing, workflow coverage and customer segment before claiming a gap."
        ],
        "disproof_tests": [
            "Buyers say the problem is infrequent or low-cost.",
            "A free spreadsheet or existing tool already solves it adequately.",
            "The person experiencing the problem cannot influence the budget.",
            "No buyer agrees to a concrete next step after a relevant demo or proposal."
        ],
        "limitations": [
            "RSS coverage is not representative of all Indian businesses.",
            "Headline keywords are heuristic and may misclassify articles.",
            "Competitor pricing, customer counts, market size and willingness to pay are not inferred from headlines."
        ],
        "feed_errors": errors
    }
    signals = {
        "updated_at": now.isoformat(),
        "total_collected": len(collected),
        "total_unique": len(unique),
        "feed_count": len(FEEDS),
        "items": unique,
        "notice": "Public market signals only. They are not customer validation or proof of willingness to pay."
    }
    (DATA / "signals.json").write_text(json.dumps(signals, ensure_ascii=False, indent=2), encoding="utf-8")
    (DATA / "daily_report.json").write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"Saved {len(unique)} unique signals and daily report. Feed errors: {len(errors)}")

if __name__ == "__main__":
    main()
