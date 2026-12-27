import json
import os
import re
import xml.etree.ElementTree as ET
from datetime import datetime, timezone
from urllib.parse import urljoin
from urllib.request import Request, urlopen

TELEGRAM_CHANNELS = [
    "QudsNen",
    "me_observer_TG",
    "iswnews_en",
    "gundemedairhs",
]

WEB_SOURCES = [
    ("Tevhid Haber", "https://www.tevhidhaber.com/"),
    ("BirGun", "https://www.birgun.net/"),
    ("Hurriyet", "https://www.hurriyet.com.tr/"),
    ("BBC Turkce", "https://www.bbc.com/turkce"),
]

RSS_CANDIDATES = [
    ("BBC Turkce", "https://feeds.bbci.co.uk/turkce/rss.xml"),
    ("Hurriyet", "https://www.hurriyet.com.tr/rss/gundem"),
    ("BirGun", "https://www.birgun.net/rss/home.xml"),
    ("Tevhid Haber", "https://www.tevhidhaber.com/rss.xml"),
]

FOCUS_KEYWORDS = [
    "filistin", "gazze", "kudus", "kudüs", "refah", "batı şeria", "hamas", "israil",
    "ortadoğu", "ortadogu", "suriye", "lübnan", "lubnan", "iran", "irak", "yemen",
    "türkiye", "turkiye", "ankara", "istanbul", "diplomasi", "meclis", "ekonomi",
    "merkez bankası", "güvenlik", "operasyon", "palestine", "gaza", "lebanon", "syria"
]

NOISE_KEYWORDS = [
    "astroloji", "burç", "magazin", "ünlü", "dizi", "galeri", "sponsorlu",
    "canlı skor", "iddaa", "indirim", "kupon", "saç modeli", "kilo verme", "fiyatı ne kadar"
]

HEADERS = {"User-Agent": "Mozilla/5.0 (compatible; KatalogAkisBot/1.0)"}


def fetch_text(url: str) -> str:
    req = Request(url, headers=HEADERS)
    with urlopen(req, timeout=20) as resp:
        return resp.read().decode("utf-8", errors="ignore")


def clean_html(text: str) -> str:
    text = re.sub(r"<[^>]+>", " ", text)
    text = re.sub(r"&nbsp;|&#39;|&quot;|&amp;", " ", text)
    return re.sub(r"\s+", " ", text).strip()


def is_relevant(title: str, summary: str = "") -> bool:
    blob = f"{title} {summary}".lower()
    if any(k in blob for k in NOISE_KEYWORDS):
        return False
    if len(title.strip()) < 18:
        return False
    return any(k in blob for k in FOCUS_KEYWORDS)


def fetch_telegram():
    items = []
    for ch in TELEGRAM_CHANNELS:
        url = f"https://t.me/s/{ch}"
        try:
            html = fetch_text(url)
        except Exception:
            continue
        blocks = re.findall(
            r'data-post="([^"]+)"[\s\S]*?<div class="tgme_widget_message_text[^"]*"[^>]*>([\s\S]*?)</div>',
            html,
        )
        for post_id, raw_text in blocks[-15:]:
            text = clean_html(raw_text)
            if not is_relevant(text):
                continue
            title = text[:110] + ("..." if len(text) > 110 else "")
            items.append({
                "id": f"tg:{post_id}",
                "source": f"TG/{ch}",
                "title": title,
                "summary": text[:240],
                "link": f"https://t.me/{post_id}",
                "time": datetime.now(timezone.utc).isoformat(),
            })
    return items


def parse_rss_items(source_name: str, xml_text: str):
    items = []
    try:
        root = ET.fromstring(xml_text)
    except Exception:
        return items
    for node in root.findall(".//item")[:20]:
        title = clean_html(node.findtext("title") or "")
        link = (node.findtext("link") or "").strip()
        desc = clean_html(node.findtext("description") or "")
        if not title or not link or not is_relevant(title, desc):
            continue
        items.append({
            "id": f"rss:{link}",
            "source": source_name,
            "title": title,
            "summary": desc[:240] or title,
            "link": link,
            "time": datetime.now(timezone.utc).isoformat(),
        })
    return items


def fetch_web_fallback(source_name: str, base_url: str):
    items = []
    try:
        html = fetch_text(base_url)
    except Exception:
        return items
    for href, raw_title in re.findall(r'<a[^>]+href="([^"]+)"[^>]*>([\s\S]*?)</a>', html):
        title = clean_html(raw_title)
        if not is_relevant(title):
            continue
        link = urljoin(base_url, href)
        items.append({
            "id": f"web:{link}",
            "source": source_name,
            "title": title,
            "summary": title,
            "link": link,
            "time": datetime.now(timezone.utc).isoformat(),
        })
        if len(items) >= 8:
            break
    return items


def fetch_web_and_rss():
    items = []
    seen_sources = set()
    for name, rss_url in RSS_CANDIDATES:
        try:
            xml_text = fetch_text(rss_url)
            parsed = parse_rss_items(name, xml_text)
            if parsed:
                items.extend(parsed)
                seen_sources.add(name)
        except Exception:
            continue
    for name, base_url in WEB_SOURCES:
        if name not in seen_sources:
            items.extend(fetch_web_fallback(name, base_url))
    return items


def load_json(path: str, default):
    if not os.path.exists(path):
        return default
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)


def build_tweet_draft(item: dict) -> str:
    base = f"[{item['source']}] {item['title']}"
    suffix = f" {item['link']}"
    if len(base) + len(suffix) > 275:
        base = base[: 272 - len(suffix)] + "..."
    return base + suffix


def render_html(news_list: list) -> str:
    cards = []
    for n in news_list[:60]:
        cards.append(
            f"<article style='border:1px solid #2b2f36;border-radius:10px;padding:14px;margin:12px 0;background:#15181d;'>"
            f"<div style='font-size:12px;color:#9aa4b2;'>{n['source']}</div>"
            f"<h2 style='margin:6px 0;font-size:18px;color:#f3f4f6;'>{n['title']}</h2>"
            f"<p style='margin:6px 0 10px;color:#cbd5e1;font-size:14px;'>{n['summary']}</p>"
            f"<a href='{n['link']}' target='_blank' rel='noopener' style='color:#60a5fa;text-decoration:none;font-size:13px;'>Kaynağa git</a>"
            f"</article>"
        )
    body = "\n".join(cards) or "<p>Henüz filtrelenmiş haber düşmedi.</p>"
    return f"""<!doctype html>
<html lang="tr">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width,initial-scale=1">
  <title>Katalog Akış</title>
</head>
<body style="margin:0;padding:20px;font-family:system-ui,sans-serif;background:#0d1015;color:#e5e7eb;">
  <main style="max-width:760px;margin:0 auto;">
    <h1 style="margin:0 0 6px;">Katalog Akış</h1>
    <p style="margin:0 0 18px;color:#9aa4b2;font-size:14px;">Filistin, Ortadoğu ve Türkiye odaklı otomatik akış</p>
    {body}
  </main>
</body>
</html>
"""


def main():
    seen = set(load_json("seen_ids.json", []))
    archive = load_json("haberler.json", [])

    fresh = []
    for item in fetch_telegram() + fetch_web_and_rss():
        if item["id"] in seen:
            continue
        seen.add(item["id"])
        fresh.append(item)

    if fresh:
        archive = (fresh + archive)[:120]
        with open("haberler.json", "w", encoding="utf-8") as f:
            json.dump(archive, f, ensure_ascii=False, indent=2)
        with open("seen_ids.json", "w", encoding="utf-8") as f:
            json.dump(sorted(seen), f, ensure_ascii=False, indent=2)
        with open("x_taslaklar.txt", "a", encoding="utf-8") as f:
            for item in fresh:
                f.write(build_tweet_draft(item) + "\n---\n")

    with open("index.html", "w", encoding="utf-8") as f:
        f.write(render_html(archive))

    print(f"Yeni haber: {len(fresh)}, Toplam arşiv: {len(archive)}")


if __name__ == "__main__":
    main()
