import json, re, time
from datetime import datetime, timezone
from urllib.request import Request, urlopen
import xml.etree.ElementTree as ET

FEEDS = [
    ("Small business India", "https://news.google.com/rss/search?q=India+small+business+MSME+software&hl=en-IN&gl=IN&ceid=IN:en"),
    ("Coaching and education", "https://news.google.com/rss/search?q=India+coaching+institute+education+technology&hl=en-IN&gl=IN&ceid=IN:en"),
    ("Retail and ecommerce", "https://news.google.com/rss/search?q=India+small+retailer+ecommerce+operations&hl=en-IN&gl=IN&ceid=IN:en"),
    ("Accounting and compliance", "https://news.google.com/rss/search?q=India+CA+firms+SME+compliance+software&hl=en-IN&gl=IN&ceid=IN:en"),
    ("Customer operations", "https://news.google.com/rss/search?q=India+small+business+customer+follow+up+automation&hl=en-IN&gl=IN&ceid=IN:en"),
    ("AI adoption", "https://news.google.com/rss/search?q=India+MSME+AI+adoption+digital+tools&hl=en-IN&gl=IN&ceid=IN:en"),
]
def clean(s):
    return re.sub(r"\s+", " ", s or "").strip()
items=[]
for topic,url in FEEDS:
    try:
        req=Request(url,headers={"User-Agent":"StartupOS/1.0 (market research feed reader)"})
        raw=urlopen(req,timeout=20).read()
        root=ET.fromstring(raw)
        for node in root.findall(".//item")[:8]:
            title=clean(node.findtext("title"))
            link=clean(node.findtext("link"))
            desc=clean(re.sub("<[^>]+>"," ",node.findtext("description") or ""))
            pub=clean(node.findtext("pubDate"))
            if title and link:
                items.append({"topic":topic,"title":title,"link":link,"summary":desc[:500],"published":pub,"source":"Google News RSS"})
        time.sleep(1)
    except Exception as e:
        print(f"Feed failed [{topic}]: {e}")
# Deduplicate by URL and keep the newest feed entries first.
seen=set(); unique=[]
for x in items:
    if x["link"] not in seen:
        seen.add(x["link"]); unique.append(x)
out={"updated_at":datetime.now(timezone.utc).isoformat(),"items":unique[:100],
     "notice":"Market signals only. Verify original sources; headlines are not customer validation."}
with open("data/signals.json","w",encoding="utf-8") as f:
    json.dump(out,f,ensure_ascii=False,indent=2)
print(f"Saved {len(unique[:100])} market signals.")
