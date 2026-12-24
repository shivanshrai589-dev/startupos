#!/usr/bin/env python3
"""StartupOS Market Radar v4 — rule-based India opportunity screening."""

import json
import re
import time
from difflib import SequenceMatcher
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from html import unescape
from pathlib import Path
from urllib.parse import quote
from urllib.request import Request, urlopen
import xml.etree.ElementTree as ET

ROOT = Path(__file__).resolve().parent
DATA = ROOT / "data"
DATA.mkdir(exist_ok=True)

MAX_PER_FEED = 20
MAX_AGE_DAYS = 30
TIMEOUT = 18

# Broader customer-segment coverage. Queries deliberately seek problems,
# not just articles about software and digitisation.
FEEDS = [
    ("Healthcare", "India clinics hospitals patient administration delays problems"),
    ("Education", "India coaching centres schools colleges fee collection admission problems"),
    ("Retail", "India small retailers inventory stock loss payment problems"),
    ("Agriculture", "India farmers small agriculture supply chain storage price problems"),
    ("Hospitality", "India hotels restaurants staff booking food wastage problems"),
    ("Logistics", "India small logistics delivery delays warehouse problems"),
    ("Local services", "India home services repair businesses customer complaints problems"),
    ("Professional services", "India CA firms accountants documentation compliance workload"),
    ("Construction", "India small contractors construction project delays payment problems"),
    ("MSME operations", "India MSME small businesses manual work cash flow operational challenges"),
    ("Waste management", "India housing societies waste collection segregation vendor problems"),
    ("Financial operations", "India small businesses invoice payment recovery cash flow delays"),
]

THEME_TERMS = {
    "manual_work": [
        "manual work", "manual process", "manual entry", "data entry",
        "paperwork", "spreadsheet", "excel sheet", "paper based",
    ],
    "missed_revenue": [
        "missed leads", "lost customers", "unpaid invoices", "payment recovery",
        "missed enquiries", "missed inquiries", "revenue loss",
    ],
    "cost_pressure": [
        "rising costs", "cost pressure", "cash flow", "working capital",
        "payment delay", "high operating costs", "thin margins",
    ],
    "compliance": [
        "compliance burden", "regulatory burden", "documentation",
        "filing delays", "audit requirements", "regulatory requirements",
    ],
    "operations": [
        "delivery delays", "inventory management", "stock loss",
        "supply chain disruption", "food wastage", "operational delays",
        "staff shortage", "order errors",
    ],
    "customer_service": [
        "customer complaints", "service complaints", "response time",
        "missed calls", "customer follow up", "customer retention",
    ],
    "access_and_affordability": [
        "lack of access", "unaffordable", "high cost of", "underserved",
        "limited access", "small towns", "rural areas",
    ],
}

BUYER_TERMS = [
    "msme", "small business", "small businesses", "retailer", "retailers",
    "clinic", "clinics", "hospital", "hospitals", "doctor", "doctors",
    "coaching centre", "coaching centres", "school", "schools",
    "college", "colleges", "farmer", "farmers", "hotel", "hotels",
    "restaurant", "restaurants", "warehouse", "logistics company",
    "transporters", "contractor", "contractors", "accountant",
    "ca firm", "service provider", "housing society", "society",
    "distributor", "distributors", "manufacturer", "manufacturers",
]

# Specific problem language is more valuable than generic technology words.
PROBLEM_TERMS = [
    "struggle", "struggling", "problem", "problems", "challenge",
    "challenges", "delay", "delayed", "failure", "shortage",
    "manual process", "human error", "errors", "loss", "losses",
    "inefficient", "difficult", "burden", "wastage", "complaint",
    "backlog", "unpaid", "uncollected", "disruption", "disruptions",
    "lack of", "unable to", "cannot afford", "missed", "fraud",
    "rejected", "breakdown", "bottleneck",
]

# These indicate actual reporting or research, but are not proof by themselves.
EVIDENCE_TERMS = [
    "survey", "study", "research", "according to", "data shows",
    "report found", "survey found", "businesses reported",
    "respondents", "interviewed", "analysis found",
]

MARKET_TERMS = [
    "market size", "market growth", "market forecast", "market share",
    "industry growth", "investment", "funding", "adoption rate",
    "market opportunity", "industry report",
]

PROMOTIONAL_TERMS = [
    "top 10 software", "top 10 tools", "best software", "best tools",
    "ultimate guide", "complete guide", "how to choose",
    "features and benefits", "free trial", "book a demo",
    "our platform", "our solution", "case study",
    "why choose us", "leading provider",
]

NOISE_TERMS = [
    "celebrity", "cricket", "movie", "stock market",
    "election result", "weather", "horoscope",
]

THEME_LABELS = {
    "manual_work": "Manual-work reduction",
    "missed_revenue": "Revenue and payment recovery",
    "cost_pressure": "Cost and cash-flow pressure",
    "compliance": "Compliance and documentation",
    "operations": "Operational inefficiencies",
    "customer_service": "Customer-service problems",
    "access_and_affordability": "Access and affordability gaps",
}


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


def make_feed_url(query):
    encoded = quote(query + " when:30d")
    return (
        "https://news.google.com/rss/search?q=" + encoded
        + "&hl=en-IN&gl=IN&ceid=IN:en"
    )


def fetch_feed(topic, query):
    url = make_feed_url(query)
    request = Request(
        url,
        headers={"User-Agent": "StartupOS-MarketRadar/4.0"},
    )
    with urlopen(request, timeout=TIMEOUT) as response:
        root = ET.fromstring(response.read())

    rows = []
    for node in root.findall(".//item")[:MAX_PER_FEED]:
        title = clean(node.findtext("title"))
        link = clean(node.findtext("link"))
        summary = clean(node.findtext("description"))[:900]
        published = clean(node.findtext("pubDate"))

        if title and link.startswith("http"):
            rows.append({
                "topic": topic,
                "title": title,
                "link": link,
                "summary": summary,
                "published": published,
                "source": "Google News RSS",
            })
    return rows


def normalized_title(title):
    title = title.lower()
    title = re.sub(r"\s+-\s+[^-]+$", "", title)
    return re.sub(r"[^a-z0-9]+", " ", title).strip()


def is_duplicate(title, previous_titles):
    current = normalized_title(title)
    current_words = set(current.split())

    for old in previous_titles:
        previous = normalized_title(old)
        old_words = set(previous.split())

        if not current or not previous:
            continue

        similarity = SequenceMatcher(None, current, previous).ratio()
        overlap = len(current_words & old_words) / max(
            1, len(current_words | old_words)
        )

        if similarity >= 0.88 or overlap >= 0.78:
            return True
    return False


def find_hits(text, terms):
    return [term for term in terms if term in text]


def analyse(item, now):
    title = item.get("title", "")
    summary = item.get("summary", "")
    topic = item.get("topic", "")

    title_lower = title.lower()
    text = (title + " " + summary + " " + topic).lower()

    published = parse_date(item.get("published", ""))
    age = (
        (now - published).total_seconds() / 86400
        if published else None
    )

    # Require a specific, identifiable pain phrase in the headline.
    # Generic words such as "problem", "challenge" or "difficulty"
    # are not sufficient on their own.
    DIRECT_PAIN_PHRASES = [
        "delayed payments", "payment delays", "late payments",
        "unpaid invoices", "overdue invoices", "invoice overdue",
        "payment not received", "payments not received",
        "stuck payments", "delayed salary", "unpaid wages",
        "stockouts", "stock-outs", "inventory loss", "ghost stock",
        "missed deliveries", "delivery delays", "shipment delays",
        "food wastage", "food waste losses", "crop losses",
        "post-harvest losses", "order errors", "billing errors",
        "fee collection delays", "appointment delays",
        "patient waiting times", "staff shortages",
        "labour shortages", "labor shortages",
        "customer complaints", "uncollected dues",
        "cash flow crisis", "working capital crunch",
        "fraud losses", "project cost overruns",
        "construction delays", "compliance violations",
        "rejected applications", "claim rejections",
    ]

    GUIDE_PHRASES = [
        "ultimate guide", "complete guide", "beginner's guide",
        "beginners guide", "how to", "how-to", "tips for",
        "ways to", "5 ways", "10 ways", "top 10",
        "top 5", "best practices", "common causes and fixes",
        "benefits of", "features and benefits", "what is",
        "everything you need to know", "step by step",
        "step-by-step", "how businesses can",
    ]

    ANNOUNCEMENT_PHRASES = [
        " launches ", " launched ", " inaugurates ",
        " inaugurated ", " opens new ", " opening of ",
        " announces ", " unveiled ", " introduces ",
        " partners with ", " signs mou ",
    ]

    theme_hits = {
        key: find_hits(text, terms)
        for key, terms in THEME_TERMS.items()
    }
    theme_hits = {
        key: values for key, values in theme_hits.items() if values
    }

    buyer_hits = find_hits(text, BUYER_TERMS)
    # Buyer must be named in the headline, not merely in the feed topic.
    title_buyer_hits = find_hits(title_lower, BUYER_TERMS)
    problem_hits = find_hits(text, PROBLEM_TERMS)
    evidence_hits = find_hits(text, EVIDENCE_TERMS)
    market_hits = find_hits(text, MARKET_TERMS)
    promotional_hits = find_hits(text, PROMOTIONAL_TERMS)
    noise_hits = find_hits(text, NOISE_TERMS)

    direct_pain_hits = [
        phrase for phrase in DIRECT_PAIN_PHRASES
        if phrase in title_lower
    ]
    guide_hits = [
        phrase for phrase in GUIDE_PHRASES
        if phrase in title_lower
    ]
    announcement_hits = [
        phrase for phrase in ANNOUNCEMENT_PHRASES
        if phrase in " " + title_lower + " "
    ]

    freshness_score = (
        5 if age is not None and age <= 3
        else 4 if age is not None and age <= 7
        else 2 if age is not None and age <= 14
        else 1
    )

    # A direct pain phrase in a headline matters more than generic
    # problem vocabulary elsewhere in an article.
    problem_score = min(45, len(direct_pain_hits) * 25)
    buyer_score = min(20, len(buyer_hits) * 7)
    theme_score = min(15, len(theme_hits) * 5)
    evidence_score = min(10, len(evidence_hits) * 5)

    promotional_penalty = min(
        30, len(promotional_hits) * 10 + len(guide_hits) * 15
    )
    noise_penalty = 30 if noise_hits else 0

    problem_total = max(
        0,
        min(
            100,
            problem_score + buyer_score + theme_score
            + evidence_score + freshness_score
            - promotional_penalty - noise_penalty,
        ),
    )

    market_score = min(
        100,
        len(market_hits) * 15 + len(evidence_hits) * 5
        + freshness_score,
    )

    # Classification hierarchy: noise and guides are not problem leads.
    is_question = (
        title_lower.strip().endswith("?")
        or title_lower.strip().startswith(("can ", "could ", "will ", "would ", "should "))
    )

    if noise_hits:
        classification = "noise"
    elif guide_hits or (promotional_hits and not direct_pain_hits):
        classification = "promotional_or_SEO"
    elif is_question or announcement_hits:
        classification = "market_trend"
    elif direct_pain_hits and title_buyer_hits:
        classification = "potential_problem_signal"
    elif direct_pain_hits:
        classification = "general_market_coverage"
    elif market_hits or evidence_hits:
        classification = "market_trend"
    else:
        classification = "general_market_coverage"

    if classification in ("promotional_or_SEO", "noise", "market_trend",
                          "general_market_coverage"):
        problem_total = min(problem_total, 15)

    if problem_total >= 65 and classification == "potential_problem_signal":
        priority = "High"
    elif problem_total >= 35 and classification in (
        "potential_problem_signal", "possible_problem_signal"
    ):
        priority = "Medium"
    else:
        priority = "Low"

    item.update({
        "pain_themes": list(theme_hits.keys()),
        "relevance_score": problem_total,
        "problem_score": problem_total,
        "market_score": market_score,
        "classification": classification,
        "score_breakdown": {
            "direct_pain_headline": problem_score,
            "buyer_clarity": buyer_score,
            "pain_themes": theme_score,
            "evidence_language": evidence_score,
            "freshness": freshness_score,
            "promotional_penalty": promotional_penalty,
            "noise_penalty": noise_penalty,
        },
        "buyer_indicators": buyer_hits[:6],
        "title_buyer_indicators": title_buyer_hits[:6],
        "problem_indicators": problem_hits[:8],
        "direct_pain_indicators": direct_pain_hits,
        "evidence_indicators": evidence_hits[:5],
        "market_indicators": market_hits[:5],
        "promotional_indicators": promotional_hits[:5] + guide_hits[:5],
        "freshness_days": round(age, 1) if age is not None else None,
        "review_priority": priority,
        "selection_reason": (
            f"Classification: {classification}. "
            f"Direct headline pain phrases: {direct_pain_hits or 'none'}. "
            f"Headline buyer indicators: {title_buyer_hits[:6] or 'none'}. "
            f"Guide indicators: {guide_hits or 'none'}."
        ),
        "evidence_type": (
            "Automated public-source screening lead. Verify the original "
            "article and interview affected customers; this is not proof "
            "of demand or willingness to pay."
        ),
    })
    return item

def main():
    now = datetime.now(timezone.utc)
    collected, errors = [], []

    for topic, query in FEEDS:
        try:
            rows = fetch_feed(topic, query)
            collected.extend(rows)
            print(f"OK: {topic} ({len(rows)} articles)")
        except Exception as exc:
            errors.append({
                "topic": topic,
                "error": str(exc)[:220],
            })
            print(f"FAILED: {topic}: {exc}")
        time.sleep(0.35)

    fresh, stale, undated = [], 0, 0

    for item in collected:
        published = parse_date(item.get("published", ""))
        if published is None:
            undated += 1
            continue

        age = (now - published).total_seconds() / 86400
        if age < -1 or age > MAX_AGE_DAYS:
            stale += 1
            continue

        fresh.append(analyse(item, now))

    unique = []
    duplicate_count = 0

    for item in sorted(
        fresh,
        key=lambda x: (
            x["problem_score"],
            -(x["freshness_days"] or 999),
        ),
        reverse=True,
    ):
        if is_duplicate(item["title"], [x["title"] for x in unique]):
            duplicate_count += 1
            continue
        unique.append(item)

    unique.sort(
        key=lambda x: (
            x["problem_score"],
            x["market_score"],
            -(x["freshness_days"] or 999),
        ),
        reverse=True,
    )
    unique = unique[:100]

    # Only genuine potential problem classifications are used
    # for the problem-discovery shortlist.
    problem_signals = [
        x for x in unique
        if x["classification"] in (
            "potential_problem_signal",
            "possible_problem_signal",
        )
    ]

    themes = {}
    for item in problem_signals:
        for theme in item["pain_themes"]:
            themes.setdefault(theme, []).append(item)

    clusters = []
    for key, rows in sorted(
        themes.items(),
        key=lambda pair: len(pair[1]),
        reverse=True,
    ):
        clusters.append({
            "theme": key,
            "label": THEME_LABELS[key],
            "signal_count": len(rows),
            "priority": "Investigate" if len(rows) >= 3 else "Watch",
            "top_signals": [
                {
                    "title": x["title"],
                    "link": x["link"],
                    "topic": x["topic"],
                }
                for x in rows[:3]
            ],
            "interpretation": (
                "Potential recurring problem language in public coverage. "
                "Frequency, severity, buyer authority and willingness to "
                "pay still require direct validation."
            ),
        })

    top_signals = problem_signals[:5]
    if not top_signals:
        # Keep the dashboard populated, but do not misrepresent these
        # fallback articles as validated problem discoveries.
        top_signals = unique[:5]

    report = {
        "generated_at": now.isoformat(),
        "headline": (
            f"{len(unique)} fresh unique signals screened "
            f"across {len(FEEDS)} India-focused customer segments"
        ),
        "executive_summary": (
            f"Screened {len(collected)} articles and identified "
            f"{len(problem_signals)} possible problem-related signals. "
            "These are research leads, not proof of customer demand."
        ),
        "top_signals": top_signals,
        "theme_clusters": clusters[:6],
        "collection_quality": {
            "total_collected": len(collected),
            "fresh_articles": len(fresh),
            "unique_articles": len(unique),
            "problem_signals": len(problem_signals),
            "stale_excluded": stale,
            "undated_excluded": undated,
            "duplicates_removed": duplicate_count,
            "feed_errors": len(errors),
        },
        "recommended_actions": [
            "Start with a problem signal that names a specific customer segment.",
            "Open the original article and verify what actually happened.",
            "Interview five people who experience the problem.",
            "Ask about the last incident, frequency, financial impact and workaround.",
            "Identify who controls the budget and who would approve a purchase.",
            "Compare existing alternatives, including spreadsheets and informal workarounds.",
            "Seek a concrete next step such as a pilot, proposal request or paid commitment.",
        ],
        "disproof_tests": [
            "The problem is rare or has little financial impact.",
            "Customers are satisfied with their existing workaround.",
            "The person experiencing the problem cannot influence purchasing.",
            "A competing product already solves the problem affordably.",
            "No buyer agrees to a concrete next step after a relevant demonstration.",
        ],
        "limitations": [
            "Google News RSS does not represent all Indian businesses or customer groups.",
            "Keyword matching cannot reliably understand context, sarcasm or article quality.",
            "A news article may describe a trend without identifying a purchasable problem.",
            "Evidence-language matches do not verify the underlying research.",
            "Promotional content may still pass the filters.",
            "Market size, competitor pricing and willingness to pay are not established.",
            "Scores are screening indicators, not probabilities of startup success.",
        ],
        "feed_errors": errors,
    }

    signals = {
        "updated_at": now.isoformat(),
        "total_collected": len(collected),
        "total_unique": len(unique),
        "feed_count": len(FEEDS),
        "items": unique,
        "notice": (
            "Public market signals only. Problem classifications are "
            "automated screening results, not customer validation."
        ),
    }

    (DATA / "signals.json").write_text(
        json.dumps(signals, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    (DATA / "daily_report.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )

    print("\n--- STARTUPOS COLLECTION SUMMARY ---")
    print(f"Collected: {len(collected)}")
    print(f"Fresh: {len(fresh)}")
    print(f"Stale excluded: {stale}")
    print(f"Undated excluded: {undated}")
    print(f"Duplicates removed: {duplicate_count}")
    print(f"Unique signals saved: {len(unique)}")
    print(f"Potential problem signals: {len(problem_signals)}")
    print(f"Feed errors: {len(errors)}")
    print(f"Top signals: {len(top_signals)}")
    print("Reports saved successfully.")


if __name__ == "__main__":
    main()
