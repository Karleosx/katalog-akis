import html
import json
import os
import re
import sys
from datetime import datetime, timezone

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
if BASE_DIR not in sys.path:
    sys.path.insert(0, BASE_DIR)

JSON_PATH = os.path.join(BASE_DIR, "ozetli_haberler.json")
OZEL_PATH = os.path.join(BASE_DIR, "ozel_haberler.json")
ARSIV_PATH = os.path.join(BASE_DIR, "site_haberler.json")
HABERLER_PATH = os.path.join(BASE_DIR, "haberler.json")
HTML_PATH = os.path.join(BASE_DIR, "index.html")

ADMIN_PIN = "2014"

# Hazir kutu (JSONBin.io) ayarlari
JSONBIN_ID = "6b3143d920bef432c7483557"
JSONBIN_KEY = "$2a$10$drKckiueEQPoxRyg2c635uo3wI6vXRTqSrOpyqFETJdLI4yWIeFIG"
JSONBIN_HEADER = "X-Access-Key"

ALLOWED_CATEGORIES = [
    "Gündem",
    "Dünya",
    "Ekonomi",
    "Teknoloji",
    "Bilim",
    "Spor",
    "Kültür",
]

ALERT_KEYWORDS = [
    "son dakika", "kritik", "acil", "seçim", "enflasyon", "merkez bankası",
    "deprem", "ateşkes", "savaş", "yapay zeka", "siber", "faiz", "borsa",
]

EMOJI_PATTERN = re.compile(
    "["
    "\U0001F300-\U0001FAFF"
    "\U0001F1E6-\U0001F1FF"
    "\U00002700-\U000027BF"
    "\U00002600-\U000026FF"
    "\uFE0F"
    "\u200D"
    "]+",
    flags=re.UNICODE,
)


def clean_text(val) -> str:
    if not val:
        return ""
    s = html.unescape(str(val))
    s = re.sub(r"<[^>]+>", " ", s)
    s = EMOJI_PATTERN.sub("", s)
    s = re.sub(r"\s+", " ", s).strip()
    return s


def load_json(path: str, default):
    if not os.path.exists(path):
        return default
    try:
        with open(path, "r", encoding="utf-8") as f:
            data = json.load(f)
            return data if isinstance(data, type(default)) else default
    except Exception:
        return default


def infer_category(rec: dict) -> str:
    analysis = rec.get("analysis") or {}
    raw = str(analysis.get("kategori") or "").strip().lower()
    mapping = {
        "gündem": "Gündem", "gundem": "Gündem", "politika": "Gündem", "siyaset": "Gündem",
        "dünya": "Dünya", "dunya": "Dünya",
        "ekonomi": "Ekonomi", "finans": "Ekonomi", "piyasa": "Ekonomi",
        "teknoloji": "Teknoloji", "yapay zeka": "Teknoloji",
        "bilim": "Bilim", "sağlık": "Bilim", "saglik": "Bilim",
        "spor": "Spor",
        "kültür": "Kültür", "kultur": "Kültür", "sanat": "Kültür", "sinema": "Kültür",
    }
    if raw in mapping:
        return mapping[raw]

    text = " ".join([
        str(analysis.get("ozgun_baslik") or ""),
        str(analysis.get("kisa_ozet") or ""),
        str(rec.get("original_title") or ""),
    ]).lower()

    if any(k in text for k in ("borsa", "enflasyon", "merkez bankası", "dolar", "altın", "ekonomi")):
        return "Ekonomi"
    if any(k in text for k in ("yapay zeka", "model", "yazılım", "telefon", "siber", "teknoloji")):
        return "Teknoloji"
    if any(k in text for k in ("araştırma", "uzay", "iklim", "bilim", "sağlık")):
        return "Bilim"
    if any(k in text for k in ("maç", "lig", "şampiyon", "transfer", "gol", "spor")):
        return "Spor"
    if any(k in text for k in ("film", "dizi", "kitap", "müzik", "sergi", "kültür")):
        return "Kültür"
    if any(k in text for k in ("israil", "gazze", "ukrayna", "rusya", "abd", "avrupa", "tel aviv", "bm")):
        return "Dünya"
    return "Gündem"


def detect_alerts(rec: dict) -> list[str]:
    existing = rec.get("alerts")
    if isinstance(existing, list) and existing:
        return [clean_text(x) for x in existing[:3] if clean_text(x)]
    analysis = rec.get("analysis") or {}
    text = " ".join([
        str(analysis.get("ozgun_baslik") or ""),
        str(analysis.get("kisa_ozet") or ""),
        str(rec.get("original_title") or ""),
    ]).lower()
    found = []
    for kw in ALERT_KEYWORDS:
        if re.search(rf"\b{re.escape(kw)}\b", text):
            found.append(kw.title())
    return found[:3]


def estimate_read_minutes(rec: dict) -> int:
    analysis = rec.get("analysis") or {}
    bullets = " ".join(str(b) for b in (analysis.get("onemli_maddeler") or []))
    body = str(analysis.get("tam_metin") or "")
    total_words = len(
        f"{analysis.get('ozgun_baslik') or ''} {analysis.get('kisa_ozet') or ''} {body} {bullets}".split()
    )
    return max(1, round(total_words / 190))


def normalize_record(rec: dict, default_fetched_at: str) -> dict | None:
    if not isinstance(rec, dict):
        return None
    if "analysis" not in rec and ("title" in rec or "summary" in rec):
        rec = dict(rec)
        rec["original_title"] = clean_text(rec.get("title") or "")
        rec["analysis"] = {
            "kategori": rec.get("category") or "Gündem",
            "ozgun_baslik": clean_text(rec.get("title") or ""),
            "kisa_ozet": clean_text(rec.get("summary") or ""),
            "tam_metin": clean_text(rec.get("content") or rec.get("summary") or ""),
            "onemli_maddeler": rec.get("bullets") or [],
            "x_paylasimi": clean_text(rec.get("tweet") or ""),
        }
        rec["media"] = {
            "image_url": rec.get("image_url") or "",
            "video_type": rec.get("video_type") or "",
            "video_url": rec.get("video_url") or "",
        }
        rec["hash"] = rec.get("hash") or rec.get("id") or ""
        rec["fetched_at"] = rec.get("fetched_at") or rec.get("date") or default_fetched_at

    key = rec.get("hash") or rec.get("url") or rec.get("original_title")
    if not key:
        return None

    item = dict(rec)
    analysis = dict(item.get("analysis") or {})
    analysis["ozgun_baslik"] = clean_text(analysis.get("ozgun_baslik") or item.get("original_title") or "Haber")
    analysis["kisa_ozet"] = clean_text(analysis.get("kisa_ozet") or "")
    raw_full = (
        analysis.get("tam_metin")
        or analysis.get("icerik")
        or analysis.get("govde")
        or item.get("content")
        or item.get("body")
        or analysis["kisa_ozet"]
    )
    analysis["tam_metin"] = clean_text(raw_full)
    analysis["onemli_maddeler"] = [
        clean_text(m) for m in (analysis.get("onemli_maddeler") or []) if clean_text(m)
    ]
    analysis["x_paylasimi"] = clean_text(analysis.get("x_paylasimi") or "")
    item["analysis"] = analysis
    item["source"] = clean_text(item.get("source") or "RSS")
    item["fetched_at"] = item.get("fetched_at") or default_fetched_at
    item.setdefault("media", {"image_url": "", "video_type": "", "video_url": ""})
    item["category"] = infer_category(item)
    item["alerts"] = detect_alerts(item)
    item["read_minutes"] = estimate_read_minutes(item)
    return item


def format_short_time(iso_str: str) -> str:
    if not iso_str:
        return ""
    try:
        dt = datetime.fromisoformat(iso_str.replace("Z", "+00:00"))
        return dt.astimezone().strftime("%d.%m %H:%M")
    except Exception:
        return ""


def highlight_keywords(escaped_text: str, alerts: list[str]) -> str:
    out = escaped_text
    for kw in alerts:
        safe_kw = html.escape(kw)
        out = re.sub(
            rf"({re.escape(safe_kw)})",
            r'<mark class="kw">\1</mark>',
            out,
            flags=re.IGNORECASE,
        )
    return out


def merge_news() -> list[dict]:
    yeni_liste = load_json(JSON_PATH, [])
    ozel_liste = load_json(OZEL_PATH, [])
    arsiv_liste = load_json(ARSIV_PATH, [])
    eski_haberler = load_json(HABERLER_PATH, [])
    now_iso = datetime.now(timezone.utc).isoformat()
    by_key = {}
    ordered_keys = []

    for item in arsiv_liste:
        norm = normalize_record(item, "2000-01-01T00:00:00+00:00")
        if not norm:
            continue
        key = norm.get("hash") or norm.get("url") or norm.get("original_title")
        by_key[key] = norm

    for source_list in (ozel_liste, yeni_liste, eski_haberler):
        for item in source_list:
            norm = normalize_record(item, now_iso)
            if not norm:
                continue
            key = norm.get("hash") or norm.get("url") or norm.get("original_title")
            by_key[key] = norm
            if key not in ordered_keys:
                ordered_keys.append(key)

    for item in arsiv_liste:
        norm = normalize_record(item, "2000-01-01T00:00:00+00:00")
        if not norm:
            continue
        key = norm.get("hash") or norm.get("url") or norm.get("original_title")
        if key and key not in ordered_keys:
            ordered_keys.append(key)

    final_list = [by_key[k] for k in ordered_keys[:150]]
    with open(ARSIV_PATH, "w", encoding="utf-8") as f:
        json.dump(final_list, f, ensure_ascii=False, indent=2)

    return final_list


def build_daily_brief_items(items: list[dict]) -> tuple[str, list[dict]]:
    if not items:
        return "Henüz bülten kaydı yok.", []

    today_local = datetime.now().astimezone().date()
    today_items = []
    for rec in items:
        raw_dt = str(rec.get("fetched_at") or "")
        try:
            dt_local = datetime.fromisoformat(raw_dt.replace("Z", "+00:00")).astimezone().date()
            if dt_local == today_local:
                today_items.append(rec)
        except Exception:
            pass

    pool = today_items if today_items else items
    cat_counts = {}
    for rec in pool:
        c = rec.get("category") or "Gündem"
        cat_counts[c] = cat_counts.get(c, 0) + 1

    top_cats = ", ".join(
        f"{k} ({v})" for k, v in sorted(cat_counts.items(), key=lambda kv: -kv[1])[:3]
    )
    scope_label = "Bugün" if today_items else "Son akış"
    headline = (
        f"{scope_label} {len(pool)} kayıt • Öne çıkanlar: {top_cats}"
        if top_cats
        else "Günün öne çıkan başlıkları"
    )

    brief_rows = []
    for idx, rec in enumerate(pool[:5]):
        analysis = rec.get("analysis") or {}
        title = str(analysis.get("ozgun_baslik") or rec.get("original_title") or "Haber")
        summary = str(analysis.get("kisa_ozet") or "")
        cat = str(rec.get("category") or "Gündem")
        real_idx = next((i for i, x in enumerate(items) if x.get("hash") == rec.get("hash")), idx)
        brief_rows.append({"idx": real_idx, "category": cat, "title": title, "summary": summary})

    return headline, brief_rows


def build_site(site_title: str = "Katalog Akis") -> str:
    items = merge_news()
    updated_str = datetime.now().astimezone().strftime("%d.%m %H:%M")
    brief_headline, brief_rows = build_daily_brief_items(items)

    brief_rows_html = "".join(
        f"""
        <button class="brief-row" type="button" onclick="openInPlayer({r['idx']})">
          <span class="brief-cat">{html.escape(r['category'])}</span>
          <span class="brief-row-title">{html.escape(r['title'])}</span>
          <span class="brief-row-sub">{html.escape(r['summary'][:130] + ('...' if len(r['summary']) > 130 else ''))}</span>
        </button>
        """
        for r in brief_rows
    )
    if not brief_rows_html:
        brief_rows_html = '<div class="brief-empty">Henüz bülten maddesi yok.</div>'

    category_counts = {c: 0 for c in ALLOWED_CATEGORIES}
    for rec in items:
        cat = rec.get("category") or infer_category(rec)
        category_counts[cat] = category_counts.get(cat, 0) + 1

    active_categories = [c for c in ALLOWED_CATEGORIES if category_counts.get(c, 0) > 0]
    extra_categories = [c for c in category_counts if c not in ALLOWED_CATEGORIES and category_counts[c] > 0]
    all_categories = active_categories + extra_categories

    tabs_html = [
        f'<button class="tab active" type="button" data-cat="all" onclick="selectCategory(this)">Tümü <span class="cnt">{len(items)}</span></button>'
    ]
    for cat in all_categories:
        cnt = category_counts.get(cat, 0)
        tabs_html.append(
            f'<button class="tab" type="button" data-cat="{html.escape(cat.lower())}" onclick="selectCategory(this)">{html.escape(cat)} <span class="cnt">{cnt}</span></button>'
        )

    cat_options = "".join(f'<option value="{html.escape(c)}">{html.escape(c)}</option>' for c in ALLOWED_CATEGORIES)

    news_payload = []
    cards_html = []

    for idx, rec in enumerate(items):
        analysis = rec.get("analysis") or {}
        media = rec.get("media") or {}
        cat = rec.get("category") or infer_category(rec)
        alerts = rec.get("alerts") or []
        rec_id = str(rec.get("hash") or idx)

        baslik_raw = str(analysis.get("ozgun_baslik") or rec.get("original_title") or "Haber")
        ozet_raw = str(analysis.get("kisa_ozet") or "")
        full_raw = str(analysis.get("tam_metin") or ozet_raw)
        x_raw = str(analysis.get("x_paylasimi") or "")
        kaynak_raw = str(rec.get("source") or "RSS")
        url_raw = str(rec.get("url") or "#")
        img_raw = str(media.get("image_url") or "")
        vtype_raw = str(media.get("video_type") or "")
        vurl_raw = str(media.get("video_url") or "")
        maddeler_raw = [str(m) for m in (analysis.get("onemli_maddeler") or []) if str(m).strip()]
        zaman = format_short_time(str(rec.get("fetched_at") or ""))
        read_min = estimate_read_minutes(rec)
        has_video = bool(vurl_raw and vtype_raw in ("mp4", "embed"))

        news_payload.append({
            "idx": idx,
            "id": rec_id,
            "category": cat,
            "source": kaynak_raw,
            "title": baslik_raw,
            "summary": ozet_raw,
            "full_text": full_raw,
            "bullets": maddeler_raw,
            "tweet": x_raw,
            "url": url_raw,
            "time": zaman,
            "read_minutes": read_min,
            "alerts": alerts,
            "image_url": img_raw,
            "video_type": vtype_raw,
            "video_url": vurl_raw,
            "has_video": has_video,
        })

        baslik_esc = html.escape(baslik_raw)
        ozet_esc = html.escape(ozet_raw)
        baslik_html = highlight_keywords(baslik_esc, alerts)
        ozet_html = highlight_keywords(ozet_esc, alerts)

        alert_badges = "".join(f'<span class="alert-pill">{html.escape(a)}</span>' for a in alerts)
        alert_class = " alert-card" if alerts else ""

        if img_raw:
            media_block = f"""
            <div class="media-box" onclick="openInPlayer({idx})">
              <img src="{html.escape(img_raw)}" alt="{baslik_esc}" loading="lazy" onerror="this.parentElement.style.display='none'">
              <div class="media-overlay"><span>{("Videoyu Aç" if has_video else "Oynatıcıda Aç")}</span></div>
            </div>
            """
        elif has_video:
            media_block = f'<div class="media-box no-img" onclick="openInPlayer({idx})"><div class="media-overlay always"><span>▶ Videoyu Aç</span></div></div>'
        else:
            media_block = ""

        maddeler_html = "".join(f"<li>{html.escape(m)}</li>" for m in maddeler_raw)
        maddeler_block = f'<ul class="bullets">{maddeler_html}</ul>' if maddeler_html else ""
        full_block = f'<div class="full-body">{html.escape(full_raw)}</div>' if full_raw and full_raw != ozet_raw else ""

        card = f"""
        <article class="card{alert_class}" id="card-{idx}" data-id="{html.escape(rec_id)}" data-cat="{html.escape(cat.lower())}" data-search="{html.escape((cat + ' ' + baslik_raw + ' ' + ozet_raw + ' ' + full_raw + ' ' + kaynak_raw).lower())}">
          <div class="meta">
            <div class="meta-left">
              <span class="cat-badge">{html.escape(cat)}</span>
              <span class="read-pill">{read_min} dk okuma</span>
              <span class="read-mark">Okundu</span>
              {alert_badges}
              <span class="source">{html.escape(kaynak_raw)}</span>
            </div>
            <div class="meta-actions">
              <button class="save-btn" id="save-{idx}" type="button" onclick="toggleSave('{html.escape(rec_id)}', {idx})">Kaydet</button>
              <button class="hide-btn" type="button" onclick="hideCard('{html.escape(rec_id)}')">Gizle</button>
            </div>
          </div>
          {media_block}
          <h2 class="title" onclick="openInPlayer({idx})">{baslik_html}</h2>
          <p class="summary">{ozet_html}</p>
          <div class="details" id="details-{idx}">
            {full_block}
            {maddeler_block}
            <div class="admin-only x-box">
              <div class="x-head">
                <span class="x-label">Admin • X Taslağı</span>
                <button class="mini-copy" type="button" onclick="copyTweet({idx})">Kopyala</button>
              </div>
              <p>{html.escape(x_raw)}</p>
            </div>
            <div class="card-footer">
              <span class="time">{html.escape(zaman)}</span>
              <a class="source-link" href="{html.escape(url_raw)}" target="_blank" rel="noopener noreferrer">Kaynağa git →</a>
            </div>
          </div>
          <div class="actions">
            <button class="play-btn" type="button" onclick="openInPlayer({idx})">{("▶ Oynatıcıda Aç" if has_video else "Oynatıcıda Oku")}</button>
            <button class="more-btn" type="button" onclick="toggleDetails({idx}, this)">Detay</button>
          </div>
        </article>
        """
        cards_html.append(card)

    if not cards_html:
        cards_html.append('<div class="empty">Henüz haber yok. Önce <b>bot.py</b> çalıştır.</div>')

    payload_json = json.dumps(news_payload, ensure_ascii=False).replace("</", "<\\/")

    page_html = f"""<!doctype html>
<html lang="tr">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>{html.escape(site_title)}</title>
  <style>
    :root {{
      --bg: #0b0e14; --surface: #121722; --card: #161c2a; --card-elev: #1e2638;
      --text: #f1f5f9; --body: #cbd5e1; --muted: #94a3b8; --accent: #38bdf8;
      --border: rgba(148, 163, 184, 0.16); --font-scale: 1;
    }}
    * {{ box-sizing: border-box; }}
    body {{
      margin: 0; font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif;
      background: radial-gradient(900px 420px at 50% -120px, rgba(56, 189, 248, 0.14), transparent 70%), var(--bg);
      color: var(--text); line-height: 1.72; padding-bottom: 86px; -webkit-tap-highlight-color: transparent;
    }}
    .topbar {{ position: sticky; top: 0; z-index: 30; background: rgba(11, 14, 20, 0.94); backdrop-filter: blur(14px); border-bottom: 1px solid var(--border); padding: 12px 16px 10px; transition: transform 0.24s ease, opacity 0.24s ease; }}
    .topbar.hidden-scroll {{ transform: translateY(-100%); opacity: 0; pointer-events: none; }}
    .topbar-inner, .container, .brief-wrap, .add-wrap {{ max-width: 740px; margin: 0 auto; }}
    .brand-row {{ display: flex; justify-content: space-between; align-items: center; gap: 8px; margin-bottom: 8px; flex-wrap: wrap; }}
    .brand {{ margin: 0; font-size: 1.24rem; font-weight: 800; background: linear-gradient(90deg, #f8fafc, var(--accent)); -webkit-background-clip: text; -webkit-text-fill-color: transparent; cursor: pointer; user-select: none; }}
    .top-actions {{ display: flex; gap: 6px; flex-wrap: wrap; }}
    .ghost-btn {{ border: 1px solid var(--border); background: var(--surface); color: var(--body); border-radius: 9px; padding: 4px 9px; font-size: 0.78rem; font-weight: 600; cursor: pointer; }}
    .ghost-btn.active {{ border-color: var(--accent); color: var(--accent); }}
    #adminBtn {{ display: none; }}
    body.owner-device #adminBtn {{ display: inline-flex; align-items: center; }}
    .search-wrap {{ display: none; margin-bottom: 8px; }}
    .search-wrap.open {{ display: block; }}
    .search {{ width: 100%; padding: 11px 14px; border-radius: 13px; border: 1px solid var(--border); background: var(--surface); color: var(--text); font-size: 0.98rem; outline: none; }}
    .tabs {{ display: flex; gap: 8px; overflow-x: auto; padding: 4px 0 2px; scrollbar-width: none; }}
    .tabs::-webkit-scrollbar {{ display: none; }}
    .tab {{ flex: 0 0 auto; border: 1px solid var(--border); background: var(--surface); color: var(--body); border-radius: 999px; padding: 6px 12px; font-size: 0.85rem; font-weight: 600; cursor: pointer; }}
    .tab.active {{ background: rgba(56, 189, 248, 0.22); border-color: rgba(56, 189, 248, 0.65); color: #fff; }}
    .brief-wrap {{ padding: 14px 16px 0; }}
    .brief-box {{ background: linear-gradient(135deg, rgba(56, 189, 248, 0.12), rgba(22, 28, 42, 0.96)); border: 1px solid rgba(56, 189, 248, 0.3); border-radius: 18px; padding: 14px 16px; }}
    .brief-head {{ display: flex; justify-content: space-between; align-items: center; font-size: 0.78rem; color: var(--accent); font-weight: 700; margin-bottom: 6px; }}
    .brief-headline {{ margin: 0 0 10px 0; font-size: calc(0.92rem * var(--font-scale)); color: var(--muted); font-weight: 600; }}
    .brief-list {{ display: grid; gap: 8px; }}
    .brief-row {{ text-align: left; width: 100%; border: 1px solid var(--border); background: rgba(11, 14, 20, 0.55); border-radius: 12px; padding: 10px 12px; cursor: pointer; display: grid; gap: 3px; }}
    .brief-cat {{ font-size: 0.72rem; color: var(--accent); font-weight: 700; }}
    .brief-row-title {{ font-size: calc(0.96rem * var(--font-scale)); color: var(--text); font-weight: 700; }}
    .brief-row-sub {{ font-size: calc(0.86rem * var(--font-scale)); color: var(--muted); line-height: 1.45; }}
    .add-wrap {{ display: none; padding: 14px 16px 0; }}
    body.is-admin .add-wrap.open {{ display: block; }}
    .add-box {{ background: var(--card); border: 1px solid rgba(56, 189, 248, 0.45); border-radius: 18px; padding: 16px; }}
    .add-grid {{ display: grid; gap: 10px; }}
    .add-row2 {{ display: grid; grid-template-columns: 1fr 1fr; gap: 8px; }}
    .add-box input, .add-box select, .add-box textarea {{ width: 100%; border-radius: 11px; border: 1px solid var(--border); background: var(--surface); color: var(--text); padding: 10px 12px; font-size: 0.94rem; }}
    .add-box textarea {{ min-height: 76px; resize: vertical; }}
    .dock-player {{ display: none; max-width: 740px; margin: 14px auto 0; padding: 0 16px; }}
    .dock-player.open {{ display: block; }}
    .dock-inner {{ background: #101624; border: 1px solid rgba(56, 189, 248, 0.45); border-radius: 20px; overflow: hidden; box-shadow: 0 16px 40px rgba(0, 0, 0, 0.45); }}
    .dock-stage {{ background: #05070c; aspect-ratio: 16 / 9; max-height: 300px; width: 100%; }}
    .dock-stage video, .dock-stage iframe, .dock-stage img {{ width: 100%; height: 100%; object-fit: cover; border: 0; display: block; }}
    .dock-body {{ padding: 14px 16px 16px; }}
    .dock-head {{ display: flex; justify-content: space-between; align-items: center; gap: 8px; margin-bottom: 8px; }}
    .dock-actions {{ display: flex; align-items: center; gap: 6px; }}
    .nav-arrow, .close-btn {{ border: 1px solid var(--border); background: var(--card-elev); color: var(--text); border-radius: 8px; height: 30px; padding: 0 9px; cursor: pointer; font-size: 0.85rem; }}
    .nav-arrow:disabled {{ opacity: 0.35; cursor: default; }}
    .dock-title {{ margin: 0 0 8px 0; font-size: calc(1.16rem * var(--font-scale)); line-height: 1.35; }}
    .dock-summary {{ margin: 0 0 10px 0; color: var(--body); font-size: calc(1rem * var(--font-scale)); }}
    .dock-full {{ margin: 0 0 12px 0; color: var(--text); font-size: calc(0.98rem * var(--font-scale)); white-space: pre-line; background: rgba(11, 14, 20, 0.45); border: 1px solid var(--border); border-radius: 12px; padding: 12px; }}
    .container {{ padding: 14px 16px 24px; display: grid; gap: 14px; }}
    body.brief-only #feed, body.brief-only .tabs {{ display: none; }}
    .card {{ background: var(--card); border: 1px solid var(--border); border-radius: 20px; padding: 16px; }}
    .card.alert-card {{ border-color: rgba(245, 158, 11, 0.45); }}
    .card.playing-hidden {{ display: none !important; }}
    .card.is-hidden {{ display: none !important; }}
    .card.is-read {{ opacity: 0.66; }}
    .read-mark {{ display: none; font-size: 0.72rem; font-weight: 700; color: #a7f3d0; background: rgba(16, 185, 129, 0.16); padding: 2px 8px; border-radius: 999px; }}
    .card.is-read .read-mark {{ display: inline-block; }}
    .meta {{ display: flex; justify-content: space-between; align-items: flex-start; gap: 8px; margin-bottom: 10px; }}
    .meta-left {{ display: flex; flex-wrap: wrap; align-items: center; gap: 6px; min-width: 0; }}
    .meta-actions {{ display: flex; gap: 5px; flex-shrink: 0; }}
    .cat-badge, .read-pill, .alert-pill {{ font-size: 0.73rem; font-weight: 700; padding: 2px 9px; border-radius: 999px; }}
    .cat-badge {{ background: rgba(56, 189, 248, 0.16); color: #e0f2fe; }}
    .read-pill {{ background: rgba(148, 163, 184, 0.15); color: var(--muted); }}
    .alert-pill {{ background: rgba(245, 158, 11, 0.18); color: #fde68a; }}
    .source {{ font-size: 0.78rem; color: var(--muted); }}
    .save-btn, .hide-btn {{ border: 1px solid var(--border); background: var(--card-elev); color: var(--text); border-radius: 10px; padding: 5px 10px; font-size: 0.8rem; font-weight: 600; cursor: pointer; }}
    .save-btn.saved {{ border-color: var(--accent); color: var(--accent); }}
    .hide-btn {{ color: #fca5a5; }}
    .media-box {{ position: relative; border-radius: 15px; overflow: hidden; margin-bottom: 12px; background: #0d121c; aspect-ratio: 16 / 9; cursor: pointer; }}
    .media-box img {{ width: 100%; height: 100%; object-fit: cover; display: block; }}
    .media-overlay {{ position: absolute; inset: 0; background: linear-gradient(to top, rgba(0,0,0,0.65), transparent 50%); display: flex; align-items: flex-end; padding: 12px; opacity: 0; transition: opacity 0.2s ease; }}
    .media-box:hover .media-overlay, .media-overlay.always {{ opacity: 1; }}
    .media-overlay span {{ background: rgba(11, 14, 20, 0.82); border: 1px solid rgba(255,255,255,0.2); padding: 5px 11px; border-radius: 999px; font-size: 0.82rem; font-weight: 700; }}
    .title {{ margin: 0 0 8px 0; font-size: calc(1.18rem * var(--font-scale)); line-height: 1.35; cursor: pointer; }}
    .summary {{ margin: 0; color: var(--body); font-size: calc(1rem * var(--font-scale)); }}
    .full-body {{ margin-bottom: 12px; color: var(--text); font-size: calc(0.98rem * var(--font-scale)); white-space: pre-line; }}
    mark.kw {{ background: rgba(245, 158, 11, 0.24); color: #fef3c7; padding: 0 3px; border-radius: 4px; }}
    .details {{ display: none; margin-top: 12px; padding-top: 12px; border-top: 1px solid var(--border); }}
    .details.open {{ display: block; }}
    .bullets {{ margin: 0 0 12px 0; padding-left: 18px; font-size: calc(0.96rem * var(--font-scale)); }}
    .bullets li {{ margin-bottom: 6px; }}
    .admin-only {{ display: none; }}
    body.is-admin .admin-only {{ display: block; }}
    .x-box {{ background: var(--card-elev); border: 1px dashed rgba(56, 189, 248, 0.45); border-radius: 12px; padding: 10px 12px; margin-bottom: 10px; }}
    .x-head {{ display: flex; justify-content: space-between; align-items: center; margin-bottom: 5px; }}
    .x-label {{ font-size: 0.72rem; color: var(--accent); font-weight: 700; }}
    .mini-copy {{ border: 1px solid var(--border); background: var(--surface); color: var(--text); border-radius: 7px; padding: 3px 9px; font-size: 0.76rem; cursor: pointer; }}
    .card-footer {{ display: flex; justify-content: space-between; align-items: center; }}
    .time {{ font-size: 0.8rem; color: var(--muted); }}
    .source-link {{ color: var(--accent); text-decoration: none; font-weight: 700; font-size: 0.9rem; }}
    .actions {{ display: grid; grid-template-columns: 1fr auto; gap: 8px; margin-top: 12px; }}
    .play-btn, .more-btn {{ border: 1px solid var(--border); background: var(--surface); color: var(--text); border-radius: 12px; padding: 10px 12px; font-size: 0.88rem; font-weight: 600; cursor: pointer; }}
    .play-btn {{ background: rgba(56, 189, 248, 0.14); border-color: rgba(56, 189, 248, 0.4); }}
    .empty {{ text-align: center; color: var(--muted); padding: 36px 16px; background: var(--card); border-radius: 20px; }}
    .bottom-nav {{ position: fixed; left: 0; right: 0; bottom: 0; z-index: 40; background: rgba(11, 14, 20, 0.95); backdrop-filter: blur(14px); border-top: 1px solid var(--border); padding: 8px 12px calc(8px + env(safe-area-inset-bottom)); }}
    .bottom-inner {{ max-width: 740px; margin: 0 auto; display: grid; grid-template-columns: repeat(4, 1fr); gap: 6px; }}
    body.is-admin .bottom-inner {{ grid-template-columns: repeat(5, 1fr); }}
    .nav-item {{ border: 0; background: transparent; color: var(--muted); border-radius: 12px; padding: 6px 4px; font-size: 0.74rem; font-weight: 700; cursor: pointer; display: flex; flex-direction: column; align-items: center; gap: 2px; }}
    .nav-item.active {{ color: var(--accent); background: rgba(56, 189, 248, 0.12); }}
    #navAdd {{ display: none; }}
    body.is-admin #navAdd {{ display: flex; }}
    .nav-icon {{ font-size: 1.05rem; line-height: 1; }}
    .toast {{ position: fixed; left: 50%; bottom: 78px; transform: translateX(-50%) translateY(80px); background: var(--accent); color: #061018; padding: 9px 16px; border-radius: 999px; font-weight: 700; opacity: 0; transition: all 0.22s ease; z-index: 60; max-width: 92vw; text-align: center; }}
    .toast.show {{ opacity: 1; transform: translateX(-50%) translateY(0); }}
  </style>
</head>
<body>
  <header class="topbar" id="topbar">
    <div class="topbar-inner">
      <div class="brand-row">
        <h1 class="brand" id="brandTitle" onclick="handleBrandTap()">{html.escape(site_title)}</h1>
        <div class="top-actions">
          <button class="ghost-btn" type="button" onclick="stepFont(-0.08)">A-</button>
          <button class="ghost-btn" type="button" onclick="stepFont(0.08)">A+</button>
          <button class="ghost-btn" id="undoHideBtn" type="button" onclick="undoHiddenCards()">Gizlenenleri Geri Al (0)</button>
          <button class="ghost-btn" id="adminBtn" type="button" onclick="toggleAdmin()">Admin</button>
        </div>
      </div>
      <div class="search-wrap" id="searchWrap">
        <input id="search" class="search" type="search" placeholder="Haberlerde ara..." oninput="applyFilters()">
      </div>
      <div class="tabs" id="tabs">{"".join(tabs_html)}</div>
    </div>
  </header>

  <section class="brief-wrap" id="briefSection">
    <div class="brief-box">
      <div class="brief-head">
        <span>GÜNÜN ÖZETİ</span>
        <span>Son: {html.escape(updated_str)}</span>
      </div>
      <p class="brief-headline admin-only">{html.escape(brief_headline)}</p>
      <div class="brief-list">{brief_rows_html}</div>
    </div>
  </section>

  <section class="add-wrap" id="addSection">
    <div class="add-box">
      <div class="dock-head">
        <strong>Haber Ekle</strong>
        <button class="close-btn" type="button" onclick="closeAddForm()">Kapat</button>
      </div>
      <div class="add-grid">
        <div class="add-row2">
          <select id="nCat">{cat_options}</select>
          <input id="nSource" type="text" placeholder="Kaynak (Örn: Özel Not)">
        </div>
        <input id="nTitle" type="text" placeholder="Haber başlığı">
        <textarea id="nSummary" placeholder="Kısa özet"></textarea>
        <textarea id="nFull" placeholder="Tam metin / detay (isteğe bağlı)"></textarea>
        <textarea id="nBullets" placeholder="Önemli maddeler (her satır 1 madde)"></textarea>
        <textarea id="nTweet" placeholder="X taslağı (isteğe bağlı)"></textarea>
        <div class="add-row2">
          <input id="nUrl" type="url" placeholder="Kaynak linki (https://...)">
          <input id="nImg" type="url" placeholder="Görsel URL (https://...)">
        </div>
        <div class="add-row2">
          <button class="play-btn" type="button" onclick="addLocalNews()">Yayına Gönder</button>
          <button class="more-btn" type="button" onclick="downloadCustomJson()">JSON İndir</button>
        </div>
      </div>
    </div>
  </section>

  <section class="dock-player" id="dockPlayer">
    <div class="dock-inner">
      <div class="dock-stage" id="dockStage"></div>
      <div class="dock-body">
        <div class="dock-head">
          <span class="cat-badge" id="dockCat"></span>
          <div class="dock-actions">
            <button class="nav-arrow" id="prevBtn" type="button" onclick="stepPlayer(-1)" aria-label="Önceki haber">←</button>
            <button class="nav-arrow" id="nextBtn" type="button" onclick="stepPlayer(1)" aria-label="Sonraki haber">→</button>
            <button class="close-btn" type="button" onclick="closePlayer()">Kapat</button>
          </div>
        </div>
        <h3 class="dock-title" id="dockTitle"></h3>
        <p class="dock-summary" id="dockSummary"></p>
        <div class="dock-full" id="dockFull"></div>
        <ul class="bullets" id="dockBullets"></ul>
        <div class="admin-only x-box">
          <div class="x-head">
            <span class="x-label">Admin • X Taslağı</span>
            <button class="mini-copy" type="button" onclick="copyTweet(activeIdx)">Kopyala</button>
          </div>
          <p id="dockTweet"></p>
        </div>
        <div class="card-footer">
          <span class="time" id="dockTime"></span>
          <a class="source-link" id="dockLink" href="#" target="_blank" rel="noopener noreferrer">Kaynağa git →</a>
        </div>
      </div>
    </div>
  </section>

  <main class="container" id="feed">{"".join(cards_html)}</main>

  <nav class="bottom-nav">
    <div class="bottom-inner">
      <button class="nav-item active" id="navFeed" type="button" onclick="setView('all')">
        <span class="nav-icon">⌂</span>
        <span>Akış</span>
      </button>
      <button class="nav-item" id="navBrief" type="button" onclick="setView('brief')">
        <span class="nav-icon">☰</span>
        <span>Günün Özeti</span>
      </button>
      <button class="nav-item" id="navSaved" type="button" onclick="setView('saved')">
        <span class="nav-icon">🔖</span>
        <span id="savedLabel">Kaydedilen</span>
      </button>
      <button class="nav-item" id="navSearch" type="button" onclick="openSearchBar()">
        <span class="nav-icon">⌕</span>
        <span>Ara</span>
      </button>
      <button class="nav-item" id="navAdd" type="button" onclick="openAddForm()">
        <span class="nav-icon">+</span>
        <span>Haber Ekle</span>
      </button>
    </div>
  </nav>

  <div id="toast" class="toast">Kopyalandı</div>

  <script>
    const BASE_NEWS = {payload_json};
    const ADMIN_PIN = "{ADMIN_PIN}";
    const JSONBIN_ID = "{JSONBIN_ID}";
    const JSONBIN_KEY = "{JSONBIN_KEY}";
    const JSONBIN_HEADER = "{JSONBIN_HEADER}";
    const READ_KEY = "ka_read_ids_v1";
    const SAVED_KEY = "ka_saved_ids_v1";
    const HIDDEN_KEY = "ka_hidden_ids_v1";
    const ADMIN_DEVICE_KEY = "ka_owner_device_v1";
    const ADMIN_ACTIVE_KEY = "ka_admin_active_v1";
    const LOCAL_NEWS_KEY = "ka_local_news_v1";

    let NEWS_DATA = [];
    let CLOUD_NEWS = [];
    let activeCat = "all";
    let viewMode = "all";
    let activeIdx = null;
    let fontScale = 1.0;
    let lastScrollY = window.scrollY;
    let brandTapCount = 0;
    let brandTapTimer = null;

    function loadSet(key) {{
      try {{ return new Set(JSON.parse(localStorage.getItem(key) || "[]")); }}
      catch {{ return new Set(); }}
    }}
    function saveSet(key, set) {{
      try {{ localStorage.setItem(key, JSON.stringify([...set])); }} catch {{}}
    }}
    function loadLocalNews() {{
      try {{ return JSON.parse(localStorage.getItem(LOCAL_NEWS_KEY) || "[]"); }}
      catch {{ return []; }}
    }}
    function saveLocalNews(arr) {{
      try {{ localStorage.setItem(LOCAL_NEWS_KEY, JSON.stringify(arr)); }} catch {{}}
    }}

    let readIds = loadSet(READ_KEY);
    let savedIds = loadSet(SAVED_KEY);
    let hiddenIds = loadSet(HIDDEN_KEY);

    function escapeHtml(s) {{
      return String(s || "").replace(/[&<>"']/g, m => ({{"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}}[m]));
    }}

    function hasCloudBox() {{
      return Boolean(JSONBIN_ID && JSONBIN_KEY);
    }}

    function normalizeCloudRecord(rec) {{
      if (Array.isArray(rec)) return rec;
      if (rec && Array.isArray(rec.haberler)) return rec.haberler;
      return [];
    }}

    async function fetchCloudNews() {{
      if (!hasCloudBox()) return [];
      try {{
        const res = await fetch(`https://api.jsonbin.io/v3/b/${{JSONBIN_ID}}/latest`, {{
          headers: {{ [JSONBIN_HEADER]: JSONBIN_KEY }}
        }});
        if (!res.ok) return [];
        const data = await res.json();
        return normalizeCloudRecord(data && data.record);
      }} catch {{
        return [];
      }}
    }}

    async function pushCloudNews(list) {{
      if (!hasCloudBox()) return false;
      try {{
        const res = await fetch(`https://api.jsonbin.io/v3/b/${{JSONBIN_ID}}`, {{
          method: "PUT",
          headers: {{
            "Content-Type": "application/json",
            [JSONBIN_HEADER]: JSONBIN_KEY
          }},
          body: JSON.stringify(list.slice(0, 100))
        }});
        if (!res.ok) {{
          const txt = await res.text().catch(() => "");
          showToast(`Kutu ${{res.status}}: ${{txt.slice(0, 45) || "reddedildi"}}`);
          return false;
        }}
        return true;
      }} catch (err) {{
        showToast("Kutu baglanti hatasi");
        return false;
      }}
    }}

    function renderExtraCards() {{
      const localArr = loadLocalNews();
      const feed = document.getElementById("feed");
      feed.querySelectorAll(".card.local-added").forEach(el => el.remove());

      const seen = new Set();
      const extra = [];
      [...CLOUD_NEWS, ...localArr].forEach(rec => {{
        const key = rec.hash || rec.title;
        if (!key || seen.has(key)) return;
        seen.add(key);
        extra.push(rec);
      }});

      const mappedExtra = extra.map((rec, i) => ({{
        ...rec,
        idx: i,
        id: rec.hash || ("local_" + i)
      }}));
      const mappedBase = BASE_NEWS.map((rec, i) => ({{
        ...rec,
        idx: extra.length + i
      }}));
      NEWS_DATA = [...mappedExtra, ...mappedBase];

      const frag = document.createDocumentFragment();
      mappedExtra.forEach(item => {{
        const bullets = Array.isArray(item.bullets) ? item.bullets.filter(Boolean) : [];
        const bulletsHtml = bullets.length
          ? `<ul class="bullets">${{bullets.map(b => `<li>${{escapeHtml(b)}}</li>`).join("")}}</ul>`
          : "";
        const fullText = item.full_text || item.summary || "";
        const fullHtml = fullText && fullText !== item.summary ? `<div class="full-body">${{escapeHtml(fullText)}}</div>` : "";
        const mediaHtml = item.image_url
          ? `<div class="media-box" onclick="openInPlayer(${{item.idx}})"><img src="${{escapeHtml(item.image_url)}}" alt="" loading="lazy" onerror="this.parentElement.style.display='none'"><div class="media-overlay"><span>Oynatıcıda Aç</span></div></div>`
          : "";
        const art = document.createElement("article");
        art.className = "card local-added";
        art.id = "card-" + item.idx;
        art.dataset.id = item.id;
        art.dataset.cat = String(item.category || "gündem").toLowerCase();
        art.dataset.search = (item.category + " " + item.title + " " + item.summary + " " + fullText + " " + item.source).toLowerCase();
        art.innerHTML = `
          <div class="meta">
            <div class="meta-left">
              <span class="cat-badge">${{escapeHtml(item.category)}}</span>
              <span class="read-pill">${{item.read_minutes || 1}} dk okuma</span>
              <span class="read-mark">Okundu</span>
              <span class="source">${{escapeHtml(item.source || "Özel")}}</span>
            </div>
            <div class="meta-actions">
              <button class="save-btn" id="save-${{item.idx}}" type="button" onclick="toggleSave('${{escapeHtml(item.id)}}', ${{item.idx}})">Kaydet</button>
              <button class="hide-btn" type="button" onclick="hideCard('${{escapeHtml(item.id)}}')">Gizle</button>
            </div>
          </div>
          ${{mediaHtml}}
          <h2 class="title" onclick="openInPlayer(${{item.idx}})">${{escapeHtml(item.title)}}</h2>
          <p class="summary">${{escapeHtml(item.summary)}}</p>
          <div class="details" id="details-${{item.idx}}">
            ${{fullHtml}}
            ${{bulletsHtml}}
            <div class="admin-only x-box">
              <div class="x-head">
                <span class="x-label">Admin • X Taslağı</span>
                <button class="mini-copy" type="button" onclick="copyTweet(${{item.idx}})">Kopyala</button>
              </div>
              <p>${{escapeHtml(item.tweet || "")}}</p>
            </div>
            <div class="card-footer">
              <span class="time">${{escapeHtml(item.time || "Şimdi")}}</span>
              <a class="source-link" href="${{escapeHtml(item.url || "#")}}" target="_blank" rel="noopener noreferrer">Kaynağa git →</a>
            </div>
          </div>
          <div class="actions">
            <button class="play-btn" type="button" onclick="openInPlayer(${{item.idx}})">Oynatıcıda Oku</button>
            <button class="more-btn" type="button" onclick="toggleDetails(${{item.idx}}, this)">Detay</button>
          </div>
        `;
        frag.appendChild(art);
      }});
      feed.prepend(frag);
    }}

    async function addLocalNews() {{
      const title = (document.getElementById("nTitle").value || "").trim();
      const summary = (document.getElementById("nSummary").value || "").trim();
      const full_text = (document.getElementById("nFull").value || "").trim() || summary;
      if (!title || !summary) {{ showToast("Başlık ve özet yaz"); return; }}
      const category = document.getElementById("nCat").value || "Gündem";
      const source = (document.getElementById("nSource").value || "").trim() || "Özel Not";
      const bullets = (document.getElementById("nBullets").value || "")
        .split("\\n").map(s => s.trim()).filter(Boolean);
      const tweet = (document.getElementById("nTweet").value || "").trim() || (title + " - " + summary.slice(0, 140));
      const url = (document.getElementById("nUrl").value || "").trim() || "#";
      const image_url = (document.getElementById("nImg").value || "").trim();

      const wordCount = (title + " " + full_text + " " + bullets.join(" ")).split(/\\s+/).filter(Boolean).length;
      const read_minutes = Math.max(1, Math.round(wordCount / 190));

      const rec = {{
        hash: "local_" + Date.now(),
        category,
        source,
        title,
        summary,
        full_text,
        bullets,
        tweet,
        url,
        time: "Şimdi",
        read_minutes,
        alerts: [],
        image_url,
        video_type: "",
        video_url: "",
        has_video: false
      }};

      const localArr = loadLocalNews();
      localArr.unshift(rec);
      saveLocalNews(localArr);

      let sent = false;
      if (hasCloudBox()) {{
        const currentCloud = await fetchCloudNews();
        currentCloud.unshift(rec);
        sent = await pushCloudNews(currentCloud);
        if (sent) CLOUD_NEWS = currentCloud;
      }}

      ["nTitle", "nSummary", "nFull", "nBullets", "nTweet", "nSource", "nUrl", "nImg"].forEach(id => {{
        document.getElementById(id).value = "";
      }});
      renderExtraCards();
      syncReadAndSavedUI();
      closeAddForm();
      if (sent) showToast("Yayına gönderildi");
      else if (!hasCloudBox()) showToast("Telefona eklendi (kutu hatası)");
    }}

    function downloadCustomJson() {{
      const arr = loadLocalNews().map(item => ({{
        hash: item.hash,
        source: item.source,
        url: item.url || "#",
        original_title: item.title,
        fetched_at: new Date().toISOString(),
        media: {{ image_url: item.image_url || "", video_type: "", video_url: "" }},
        analysis: {{
          kategori: item.category,
          ozgun_baslik: item.title,
          kisa_ozet: item.summary,
          tam_metin: item.full_text || item.summary,
          onemli_maddeler: item.bullets || [],
          x_paylasimi: item.tweet || ""
        }}
      }}));
      const blob = new Blob([JSON.stringify(arr, null, 2)], {{ type: "application/json" }});
      const url = URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      a.download = "ozel_haberler.json";
      a.click();
      URL.revokeObjectURL(url);
      showToast("ozel_haberler.json indirildi");
    }}

    function openAddForm() {{
      document.getElementById("addSection").classList.add("open");
      document.getElementById("navAdd").classList.add("active");
      document.getElementById("addSection").scrollIntoView({{ behavior: "smooth" }});
      setTimeout(() => document.getElementById("nTitle").focus(), 300);
    }}

    function closeAddForm() {{
      document.getElementById("addSection").classList.remove("open");
      document.getElementById("navAdd").classList.remove("active");
    }}

    function setAdminState(active, persistDevice = true) {{
      if (persistDevice) {{
        try {{ localStorage.setItem(ADMIN_DEVICE_KEY, "1"); }} catch {{}}
      }}
      try {{ localStorage.setItem(ADMIN_ACTIVE_KEY, active ? "1" : "0"); }} catch {{}}
      document.body.classList.add("owner-device");
      document.body.classList.toggle("is-admin", active);
      document.getElementById("adminBtn").classList.toggle("active", active);
      document.getElementById("adminBtn").textContent = active ? "Admin Açık" : "Admin";
      if (!active) closeAddForm();
    }}

    function initAdminSession() {{
      let isOwner = false, isActive = false;
      try {{
        isOwner = localStorage.getItem(ADMIN_DEVICE_KEY) === "1";
        isActive = localStorage.getItem(ADMIN_ACTIVE_KEY) === "1";
      }} catch {{}}
      if (isOwner) {{
        document.body.classList.add("owner-device");
        if (isActive) {{
          document.body.classList.add("is-admin");
          document.getElementById("adminBtn").classList.add("active");
          document.getElementById("adminBtn").textContent = "Admin Açık";
        }}
      }}
    }}

    function handleBrandTap() {{
      brandTapCount += 1;
      clearTimeout(brandTapTimer);
      brandTapTimer = setTimeout(() => {{ brandTapCount = 0; }}, 1200);
      if (brandTapCount >= 5) {{
        brandTapCount = 0;
        if (localStorage.getItem(ADMIN_DEVICE_KEY) === "1") {{
          setAdminState(true, true);
          showToast("Admin modu açıldı");
          return;
        }}
        const pin = prompt("Admin PIN:");
        if (pin === ADMIN_PIN) {{
          setAdminState(true, true);
          showToast("Bu cihaz admin olarak kaydedildi");
        }} else if (pin !== null) {{
          showToast("PIN hatalı");
        }}
      }}
    }}

    function toggleAdmin() {{
      const active = !document.body.classList.contains("is-admin");
      setAdminState(active, true);
      showToast(active ? "Admin modu açıldı" : "Admin kapatıldı");
    }}

    function syncReadAndSavedUI() {{
      NEWS_DATA.forEach(item => {{
        const card = document.getElementById("card-" + item.idx);
        const btn = document.getElementById("save-" + item.idx);
        if (card) {{
          card.classList.toggle("is-read", readIds.has(item.id));
          card.classList.toggle("is-hidden", hiddenIds.has(item.id));
        }}
        if (btn) {{
          const isSaved = savedIds.has(item.id);
          btn.classList.toggle("saved", isSaved);
          btn.textContent = isSaved ? "Kaydedildi" : "Kaydet";
        }}
      }});
      document.getElementById("savedLabel").textContent = "Kaydedilen (" + savedIds.size + ")";
      const undoBtn = document.getElementById("undoHideBtn");
      if (undoBtn) {{
        undoBtn.textContent = "Gizlenenleri Geri Al (" + hiddenIds.size + ")";
        undoBtn.classList.toggle("active", hiddenIds.size > 0);
      }}
    }}

    function hideCard(id) {{
      if (!id) return;
      hiddenIds.add(id);
      saveSet(HIDDEN_KEY, hiddenIds);
      syncReadAndSavedUI();
      applyFilters();
      showToast("Haber gizlendi");
    }}

    function undoHiddenCards() {{
      if (!hiddenIds.size) {{ showToast("Gizlenen haber yok"); return; }}
      hiddenIds.clear();
      saveSet(HIDDEN_KEY, hiddenIds);
      syncReadAndSavedUI();
      applyFilters();
      showToast("Gizlenen haberler geri alındı");
    }}

    function markRead(id) {{ if (!id) return; readIds.add(id); saveSet(READ_KEY, readIds); syncReadAndSavedUI(); }}
    function toggleSave(id) {{
      if (savedIds.has(id)) savedIds.delete(id); else savedIds.add(id);
      saveSet(SAVED_KEY, savedIds); syncReadAndSavedUI();
      showToast(savedIds.has(id) ? "Kaydedilenlere eklendi" : "Kaydedilenlerden çıkarıldı");
      if (viewMode === "saved") applyFilters();
    }}
    function stepFont(d) {{ fontScale = Math.min(1.24, Math.max(0.9, +(fontScale + d).toFixed(2))); document.documentElement.style.setProperty("--font-scale", fontScale); }}
    function getVisibleIndices() {{
      const q = (document.getElementById("search").value || "").trim().toLowerCase();
      return NEWS_DATA.filter(item => {{
        const c = document.getElementById("card-" + item.idx);
        if (!c || hiddenIds.has(item.id)) return false;
        return (viewMode !== "saved" || savedIds.has(item.id)) && (activeCat === "all" || c.dataset.cat === activeCat) && (!q || (c.dataset.search || "").includes(q));
      }}).map(item => item.idx);
    }}
    function updateNavArrows() {{
      const prevBtn = document.getElementById("prevBtn"), nextBtn = document.getElementById("nextBtn");
      if (!prevBtn || !nextBtn || activeIdx === null) return;
      const list = getVisibleIndices(), pos = list.indexOf(activeIdx);
      prevBtn.disabled = pos <= 0; nextBtn.disabled = pos === -1 || pos >= list.length - 1;
    }}
    function stepPlayer(d) {{ if (activeIdx === null) return; const list = getVisibleIndices(), pos = list.indexOf(activeIdx); if (pos !== -1 && list[pos + d] !== undefined) openInPlayer(list[pos + d]); }}
    function syncHiddenCard() {{ document.querySelectorAll(".card").forEach(c => c.classList.remove("playing-hidden")); if (activeIdx !== null) {{ const c = document.getElementById("card-" + activeIdx); if (c) c.classList.add("playing-hidden"); }} }}

    function openInPlayer(idx) {{
      const item = NEWS_DATA[idx]; if (!item) return;
      if (viewMode === "brief") setView("all", false);
      activeIdx = idx; markRead(item.id); syncHiddenCard();
      const dock = document.getElementById("dockPlayer"), stage = document.getElementById("dockStage");
      if (item.video_type === "mp4" && item.video_url) stage.innerHTML = `<video src="${{item.video_url}}" poster="${{item.image_url || ""}}" controls autoplay playsinline></video>`;
      else if (item.video_type === "embed" && item.video_url) {{ const sep = item.video_url.includes("?") ? "&" : "?"; stage.innerHTML = `<iframe src="${{item.video_url}}${{sep}}autoplay=1" allow="autoplay; encrypted-media" allowfullscreen></iframe>`; }}
      else if (item.image_url) stage.innerHTML = `<img src="${{item.image_url}}" alt="">`;
      else stage.innerHTML = `<div style="display:flex;height:100%;align-items:center;justify-content:center;color:#94a3b8;padding:16px;text-align:center;">Bu haberde gömülü video yok; detay aşağıda.</div>`;
      document.getElementById("dockCat").textContent = item.category + " • " + item.source + " • " + item.read_minutes + " dk okuma";
      document.getElementById("dockTitle").textContent = item.title;
      document.getElementById("dockSummary").textContent = item.summary;
      const fullEl = document.getElementById("dockFull");
      const fullText = item.full_text || "";
      if (fullText && fullText !== item.summary) {{ fullEl.textContent = fullText; fullEl.style.display = "block"; }}
      else {{ fullEl.style.display = "none"; }}
      document.getElementById("dockTweet").textContent = item.tweet || "";
      document.getElementById("dockTime").textContent = item.time || "";
      document.getElementById("dockLink").href = item.url || "#";
      document.getElementById("dockBullets").innerHTML = (item.bullets || []).map(b => `<li>${{escapeHtml(b)}}</li>`).join("");
      updateNavArrows(); dock.classList.add("open");
      document.getElementById("topbar").classList.remove("hidden-scroll");
      window.scrollTo({{ top: 0, behavior: "smooth" }});
    }}

    function closePlayer() {{ activeIdx = null; syncHiddenCard(); document.getElementById("dockStage").innerHTML = ""; document.getElementById("dockPlayer").classList.remove("open"); }}
    function selectCategory(btn) {{ activeCat = btn.dataset.cat || "all"; document.querySelectorAll(".tab").forEach(t => t.classList.remove("active")); btn.classList.add("active"); applyFilters(); }}
    function setView(mode, scroll = true) {{
      viewMode = mode; document.body.classList.toggle("brief-only", mode === "brief");
      document.getElementById("navFeed").classList.toggle("active", mode === "all");
      document.getElementById("navBrief").classList.toggle("active", mode === "brief");
      document.getElementById("navSaved").classList.toggle("active", mode === "saved");
      applyFilters(); if (scroll) {{ document.getElementById("topbar").classList.remove("hidden-scroll"); window.scrollTo({{ top: 0, behavior: "smooth" }}); }}
    }}
    function openSearchBar() {{ if (viewMode === "brief") setView("all", false); const w = document.getElementById("searchWrap"); document.getElementById("topbar").classList.remove("hidden-scroll"); w.classList.add("open"); document.getElementById("search").focus(); }}
    function toggleDetails(idx, btn) {{ const item = NEWS_DATA[idx]; if (item) markRead(item.id); const el = document.getElementById("details-" + idx); if (!el) return; const open = el.classList.toggle("open"); if (btn) btn.textContent = open ? "Kapat" : "Detay"; }}
    function showToast(msg) {{ const t = document.getElementById("toast"); t.textContent = msg; t.classList.add("show"); setTimeout(() => t.classList.remove("show"), 2600); }}
    function fallbackCopy(text) {{
      const ta = document.createElement("textarea");
      ta.value = text; ta.setAttribute("readonly", ""); ta.style.position = "fixed"; ta.style.top = "-9999px";
      document.body.appendChild(ta); ta.focus(); ta.select(); ta.setSelectionRange(0, text.length);
      let ok = false; try {{ ok = document.execCommand("copy"); }} catch {{ ok = false; }}
      document.body.removeChild(ta); return ok;
    }}
    function copyTweet(idx) {{
      const item = NEWS_DATA[idx], text = item ? (item.tweet || "") : "";
      if (!text) {{ showToast("Kopyalanacak X taslağı yok"); return; }}
      if (navigator.clipboard && window.isSecureContext && navigator.clipboard.writeText) {{
        navigator.clipboard.writeText(text).then(() => showToast("X taslağı kopyalandı")).catch(() => {{ if (fallbackCopy(text)) showToast("X taslağı kopyalandı"); else prompt("X taslağını kopyala:", text); }});
      }} else {{ if (fallbackCopy(text)) showToast("X taslağı kopyalandı"); else prompt("X taslağını kopyala:", text); }}
    }}
    function applyFilters() {{
      const q = (document.getElementById("search").value || "").trim().toLowerCase();
      document.querySelectorAll(".card").forEach(card => {{
        const id = card.dataset.id;
        const ok = !hiddenIds.has(id) && (viewMode !== "saved" || savedIds.has(id)) && (activeCat === "all" || card.dataset.cat === activeCat) && (!q || (card.dataset.search || "").includes(q));
        card.style.display = ok ? "" : "none";
      }});
      syncHiddenCard(); updateNavArrows();
    }}
    window.addEventListener("scroll", () => {{ const y = window.scrollY, bar = document.getElementById("topbar"); if (y > 110 && y > lastScrollY + 8) bar.classList.add("hidden-scroll"); else if (y < lastScrollY - 8 || y < 60) bar.classList.remove("hidden-scroll"); lastScrollY = y; }}, {{ passive: true }});

    (async function boot() {{
      renderExtraCards();
      initAdminSession();
      syncReadAndSavedUI();
      if (hasCloudBox()) {{
        CLOUD_NEWS = await fetchCloudNews();
        renderExtraCards();
        syncReadAndSavedUI();
      }}
    }})();
  </script>
</body>
</html>
"""

    with open(HTML_PATH, "w", encoding="utf-8") as f:
        f.write(page_html)

    return HTML_PATH


if __name__ == "__main__":
    out = build_site()
    print(f"Site olusturuldu: {out}")
