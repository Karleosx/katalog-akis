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
ARSIV_PATH = os.path.join(BASE_DIR, "site_haberler.json")
HTML_PATH = os.path.join(BASE_DIR, "index.html")

ADMIN_PIN = "2014"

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
        return [str(x) for x in existing[:3]]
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
    arsiv_liste = load_json(ARSIV_PATH, [])
    now_iso = datetime.now(timezone.utc).isoformat()
    by_key = {}

    for item in arsiv_liste:
        if not isinstance(item, dict):
            continue
        key = item.get("hash") or item.get("url") or item.get("original_title")
        if not key:
            continue
        item = dict(item)
        item.setdefault("fetched_at", "2000-01-01T00:00:00+00:00")
        item.setdefault("media", {"image_url": "", "video_type": "", "video_url": ""})
        item["category"] = infer_category(item)
        item["alerts"] = detect_alerts(item)
        by_key[key] = item

    ordered_keys = []
    for item in yeni_liste:
        if not isinstance(item, dict):
            continue
        key = item.get("hash") or item.get("url") or item.get("original_title")
        if not key:
            continue
        item = dict(item)
        item["fetched_at"] = item.get("fetched_at") or now_iso
        item.setdefault("media", {"image_url": "", "video_type": "", "video_url": ""})
        item["category"] = infer_category(item)
        item["alerts"] = detect_alerts(item)
        by_key[key] = item
        if key not in ordered_keys:
            ordered_keys.append(key)

    for item in arsiv_liste:
        if not isinstance(item, dict):
            continue
        key = item.get("hash") or item.get("url") or item.get("original_title")
        if key and key not in ordered_keys:
            ordered_keys.append(key)

    final_list = [by_key[k] for k in ordered_keys[:150]]
    with open(ARSIV_PATH, "w", encoding="utf-8") as f:
        json.dump(final_list, f, ensure_ascii=False, indent=2)

    return final_list


def build_daily_brief(items: list[dict]) -> str:
    if not items:
        return "Henüz özetlenmiş haber bulunmuyor."
    titles = []
    for rec in items[:4]:
        a = rec.get("analysis") or {}
        t = str(a.get("ozgun_baslik") or rec.get("original_title") or "").strip()
        if t:
            titles.append(t)
    if not titles:
        return "Günlük özet hazırlanıyor."
    return f"Bugün öne çıkan başlıklar: {'; '.join(titles)}."


def build_site(site_title: str = "Katalog Akis") -> str:
    items = merge_news()
    updated_str = datetime.now().astimezone().strftime("%d.%m %H:%M")
    daily_brief = build_daily_brief(items)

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
        x_raw = str(analysis.get("x_paylasimi") or "")
        kaynak_raw = str(rec.get("source") or "RSS")
        url_raw = str(rec.get("url") or "#")
        img_raw = str(media.get("image_url") or "")
        vtype_raw = str(media.get("video_type") or "")
        vurl_raw = str(media.get("video_url") or "")
        maddeler_raw = [str(m) for m in (analysis.get("onemli_maddeler") or []) if str(m).strip()]
        zaman = format_short_time(str(rec.get("fetched_at") or ""))
        read_min = int(rec.get("read_minutes") or max(1, round(len((baslik_raw + " " + ozet_raw).split()) / 45)))
        has_video = bool(vurl_raw and vtype_raw in ("mp4", "embed"))

        news_payload.append({
            "idx": idx,
            "id": rec_id,
            "category": cat,
            "source": kaynak_raw,
            "title": baslik_raw,
            "summary": ozet_raw,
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

        card = f"""
        <article class="card{alert_class}" id="card-{idx}" data-id="{html.escape(rec_id)}" data-cat="{html.escape(cat.lower())}" data-search="{html.escape((cat + ' ' + baslik_raw + ' ' + ozet_raw + ' ' + kaynak_raw).lower())}">
          <div class="meta">
            <div class="meta-left">
              <span class="cat-badge">{html.escape(cat)}</span>
              <span class="read-pill">{read_min} dk</span>
              <span class="read-mark">Okundu</span>
              {alert_badges}
              <span class="source">{html.escape(kaynak_raw)}</span>
            </div>
            <button class="save-btn" id="save-{idx}" type="button" onclick="toggleSave('{html.escape(rec_id)}', {idx})">Kaydet</button>
          </div>
          {media_block}
          <h2 class="title" onclick="openInPlayer({idx})">{baslik_html}</h2>
          <p class="summary">{ozet_html}</p>
          <div class="details" id="details-{idx}">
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
        cards_html.append('<div class="empty">Henüz haber yok. Önce <b>ozetleyici.py</b> çalıştır.</div>')

    payload_json = json.dumps(news_payload, ensure_ascii=False).replace("</", "<\\/")

    page_html = f"""<!doctype html>
<html lang="tr">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>{html.escape(site_title)}</title>
  <style>
    :root {{
      --bg: #0b0e14;
      --surface: #121722;
      --card: #161c2a;
      --card-elev: #1e2638;
      --text: #f1f5f9;
      --body: #cbd5e1;
      --muted: #94a3b8;
      --accent: #38bdf8;
      --warn: #f59e0b;
      --border: rgba(148, 163, 184, 0.16);
      --font-scale: 1;
    }}
    * {{ box-sizing: border-box; }}
    body {{
      margin: 0;
      font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif;
      background: radial-gradient(900px 420px at 50% -120px, rgba(56, 189, 248, 0.14), transparent 70%), var(--bg);
      color: var(--text);
      line-height: 1.72;
      padding-bottom: 84px;
      -webkit-tap-highlight-color: transparent;
    }}
    .topbar {{
      position: sticky;
      top: 0;
      z-index: 30;
      background: rgba(11, 14, 20, 0.94);
      backdrop-filter: blur(14px);
      border-bottom: 1px solid var(--border);
      padding: 12px 16px 10px;
      transition: transform 0.24s ease, opacity 0.24s ease;
    }}
    .topbar.hidden-scroll {{
      transform: translateY(-100%);
      opacity: 0;
      pointer-events: none;
    }}
    .topbar-inner, .container, .brief-wrap {{
      max-width: 740px;
      margin: 0 auto;
    }}
    .brand-row {{
      display: flex;
      justify-content: space-between;
      align-items: center;
      gap: 8px;
      margin-bottom: 8px;
    }}
    .brand {{
      margin: 0;
      font-size: 1.24rem;
      font-weight: 800;
      background: linear-gradient(90deg, #f8fafc, var(--accent));
      -webkit-background-clip: text;
      -webkit-text-fill-color: transparent;
    }}
    .top-actions {{ display: flex; gap: 6px; }}
    .ghost-btn {{
      border: 1px solid var(--border);
      background: var(--surface);
      color: var(--body);
      border-radius: 9px;
      padding: 4px 9px;
      font-size: 0.78rem;
      font-weight: 600;
      cursor: pointer;
    }}
    .ghost-btn.active {{ border-color: var(--accent); color: var(--accent); }}
    .search-wrap {{ display: none; margin-bottom: 8px; }}
    .search-wrap.open {{ display: block; }}
    .search {{
      width: 100%;
      padding: 11px 14px;
      border-radius: 13px;
      border: 1px solid var(--border);
      background: var(--surface);
      color: var(--text);
      font-size: 0.98rem;
      outline: none;
    }}
    .tabs {{
      display: flex;
      gap: 8px;
      overflow-x: auto;
      padding: 4px 0 2px;
      scrollbar-width: none;
    }}
    .tabs::-webkit-scrollbar {{ display: none; }}
    .tab {{
      flex: 0 0 auto;
      border: 1px solid var(--border);
      background: var(--surface);
      color: var(--body);
      border-radius: 999px;
      padding: 6px 12px;
      font-size: 0.85rem;
      font-weight: 600;
      cursor: pointer;
    }}
    .tab.active {{ background: rgba(56, 189, 248, 0.22); border-color: rgba(56, 189, 248, 0.65); color: #fff; }}
    .brief-wrap {{ padding: 14px 16px 0; }}
    .brief-box {{
      background: linear-gradient(135deg, rgba(56, 189, 248, 0.11), rgba(22, 28, 42, 0.95));
      border: 1px solid rgba(56, 189, 248, 0.28);
      border-radius: 18px;
      padding: 13px 16px;
    }}
    .brief-head {{
      display: flex;
      justify-content: space-between;
      align-items: center;
      font-size: 0.78rem;
      color: var(--accent);
      font-weight: 700;
      margin-bottom: 4px;
    }}
    .brief-text {{ margin: 0; font-size: calc(0.95rem * var(--font-scale)); color: var(--body); }}
    .dock-player {{ display: none; max-width: 740px; margin: 14px auto 0; padding: 0 16px; }}
    .dock-player.open {{ display: block; }}
    .dock-inner {{
      background: #101624;
      border: 1px solid rgba(56, 189, 248, 0.45);
      border-radius: 20px;
      overflow: hidden;
      box-shadow: 0 16px 40px rgba(0, 0, 0, 0.45);
    }}
    .dock-stage {{ background: #05070c; aspect-ratio: 16 / 9; max-height: 300px; width: 100%; }}
    .dock-stage video, .dock-stage iframe, .dock-stage img {{ width: 100%; height: 100%; object-fit: cover; border: 0; display: block; }}
    .dock-body {{ padding: 14px 16px 16px; }}
    .dock-head {{ display: flex; justify-content: space-between; align-items: center; gap: 8px; margin-bottom: 8px; }}
    .dock-actions {{ display: flex; align-items: center; gap: 6px; }}
    .nav-arrow, .close-btn {{
      border: 1px solid var(--border);
      background: var(--card-elev);
      color: var(--text);
      border-radius: 8px;
      height: 30px;
      padding: 0 9px;
      cursor: pointer;
      font-size: 0.85rem;
    }}
    .nav-arrow:disabled {{ opacity: 0.35; cursor: default; }}
    .dock-title {{ margin: 0 0 8px 0; font-size: calc(1.16rem * var(--font-scale)); line-height: 1.35; }}
    .dock-summary {{ margin: 0 0 10px 0; color: var(--body); font-size: calc(1rem * var(--font-scale)); }}
    .container {{ padding: 14px 16px 24px; display: grid; gap: 14px; }}
    .card {{ background: var(--card); border: 1px solid var(--border); border-radius: 20px; padding: 16px; }}
    .card.alert-card {{ border-color: rgba(245, 158, 11, 0.45); }}
    .card.playing-hidden {{ display: none !important; }}
    .card.is-read {{ opacity: 0.66; }}
    .read-mark {{
      display: none;
      font-size: 0.72rem;
      font-weight: 700;
      color: #a7f3d0;
      background: rgba(16, 185, 129, 0.16);
      padding: 2px 8px;
      border-radius: 999px;
    }}
    .card.is-read .read-mark {{ display: inline-block; }}
    .meta {{ display: flex; justify-content: space-between; align-items: center; gap: 8px; margin-bottom: 10px; }}
    .meta-left {{ display: flex; flex-wrap: wrap; align-items: center; gap: 6px; min-width: 0; }}
    .cat-badge, .read-pill, .alert-pill {{ font-size: 0.73rem; font-weight: 700; padding: 2px 9px; border-radius: 999px; }}
    .cat-badge {{ background: rgba(56, 189, 248, 0.16); color: #e0f2fe; }}
    .read-pill {{ background: rgba(148, 163, 184, 0.15); color: var(--muted); }}
    .alert-pill {{ background: rgba(245, 158, 11, 0.18); color: #fde68a; }}
    .source {{ font-size: 0.78rem; color: var(--muted); }}
    .save-btn {{
      border: 1px solid var(--border);
      background: var(--card-elev);
      color: var(--text);
      border-radius: 10px;
      padding: 5px 10px;
      font-size: 0.8rem;
      font-weight: 600;
      cursor: pointer;
    }}
    .save-btn.saved {{ border-color: var(--accent); color: var(--accent); }}
    .media-box {{ position: relative; border-radius: 15px; overflow: hidden; margin-bottom: 12px; background: #0d121c; aspect-ratio: 16 / 9; cursor: pointer; }}
    .media-box img {{ width: 100%; height: 100%; object-fit: cover; display: block; }}
    .media-overlay {{ position: absolute; inset: 0; background: linear-gradient(to top, rgba(0,0,0,0.65), transparent 50%); display: flex; align-items: flex-end; padding: 12px; opacity: 0; transition: opacity 0.2s ease; }}
    .media-box:hover .media-overlay, .media-overlay.always {{ opacity: 1; }}
    .media-overlay span {{ background: rgba(11, 14, 20, 0.82); border: 1px solid rgba(255,255,255,0.2); padding: 5px 11px; border-radius: 999px; font-size: 0.82rem; font-weight: 700; }}
    .title {{ margin: 0 0 8px 0; font-size: calc(1.18rem * var(--font-scale)); line-height: 1.35; cursor: pointer; }}
    .summary {{ margin: 0; color: var(--body); font-size: calc(1rem * var(--font-scale)); }}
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
    .mini-copy {{ border: 1px solid var(--border); background: var(--surface); color: var(--text); border-radius: 7px; padding: 3px 8px; font-size: 0.75rem; cursor: pointer; }}
    .card-footer {{ display: flex; justify-content: space-between; align-items: center; }}
    .time {{ font-size: 0.8rem; color: var(--muted); }}
    .source-link {{ color: var(--accent); text-decoration: none; font-weight: 700; font-size: 0.9rem; }}
    .actions {{ display: grid; grid-template-columns: 1fr auto; gap: 8px; margin-top: 12px; }}
    .play-btn, .more-btn {{ border: 1px solid var(--border); background: var(--surface); color: var(--text); border-radius: 12px; padding: 10px 12px; font-size: 0.88rem; font-weight: 600; cursor: pointer; }}
    .play-btn {{ background: rgba(56, 189, 248, 0.14); border-color: rgba(56, 189, 248, 0.4); }}
    .empty {{ text-align: center; color: var(--muted); padding: 36px 16px; background: var(--card); border-radius: 20px; }}
    .bottom-nav {{
      position: fixed;
      left: 0; right: 0; bottom: 0;
      z-index: 40;
      background: rgba(11, 14, 20, 0.95);
      backdrop-filter: blur(14px);
      border-top: 1px solid var(--border);
      padding: 8px 14px calc(8px + env(safe-area-inset-bottom));
    }}
    .bottom-inner {{
      max-width: 740px;
      margin: 0 auto;
      display: grid;
      grid-template-columns: repeat(4, 1fr);
      gap: 6px;
    }}
    .nav-item {{
      border: 0;
      background: transparent;
      color: var(--muted);
      border-radius: 12px;
      padding: 6px 4px;
      font-size: 0.78rem;
      font-weight: 700;
      cursor: pointer;
      display: flex;
      flex-direction: column;
      align-items: center;
      gap: 2px;
    }}
    .nav-item.active {{ color: var(--accent); background: rgba(56, 189, 248, 0.12); }}
    .nav-icon {{ font-size: 1.05rem; line-height: 1; }}
    .toast {{
      position: fixed;
      left: 50%;
      bottom: 76px;
      transform: translateX(-50%) translateY(80px);
      background: var(--accent);
      color: #061018;
      padding: 9px 16px;
      border-radius: 999px;
      font-weight: 700;
      opacity: 0;
      transition: all 0.22s ease;
      z-index: 60;
    }}
    .toast.show {{ opacity: 1; transform: translateX(-50%) translateY(0); }}
  </style>
</head>
<body>
  <header class="topbar" id="topbar">
    <div class="topbar-inner">
      <div class="brand-row">
        <h1 class="brand">{html.escape(site_title)}</h1>
        <div class="top-actions">
          <button class="ghost-btn" type="button" onclick="stepFont(-0.08)">A-</button>
          <button class="ghost-btn" type="button" onclick="stepFont(0.08)">A+</button>
          <button class="ghost-btn" id="adminBtn" type="button" onclick="toggleAdmin()">Admin</button>
        </div>
      </div>
      <div class="search-wrap" id="searchWrap">
        <input id="search" class="search" type="search" placeholder="Haberlerde ara..." oninput="applyFilters()">
      </div>
      <div class="tabs" id="tabs">{"".join(tabs_html)}</div>
    </div>
  </header>

  <section class="brief-wrap">
    <div class="brief-box">
      <div class="brief-head">
        <span>GÜNÜN ÖZETİ</span>
        <span>Son: {html.escape(updated_str)}</span>
      </div>
      <p class="brief-text">{html.escape(daily_brief)}</p>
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
      <button class="nav-item" id="navSaved" type="button" onclick="setView('saved')">
        <span class="nav-icon">🔖</span>
        <span id="savedLabel">Kaydedilen</span>
      </button>
      <button class="nav-item" id="navSearch" type="button" onclick="openSearchBar()">
        <span class="nav-icon">⌕</span>
        <span>Ara</span>
      </button>
      <button class="nav-item" type="button" onclick="scrollTopSmooth()">
        <span class="nav-icon">↑</span>
        <span>Üst</span>
      </button>
    </div>
  </nav>

  <div id="toast" class="toast">Kopyalandı</div>

  <script>
    const NEWS_DATA = {payload_json};
    const ADMIN_PIN = "{ADMIN_PIN}";
    const READ_KEY = "ka_read_ids_v1";
    const SAVED_KEY = "ka_saved_ids_v1";
    const ADMIN_KEY = "ka_admin_v1";

    let activeCat = "all";
    let viewMode = "all";
    let activeIdx = null;
    let fontScale = 1.0;
    let lastScrollY = window.scrollY;

    function loadSet(key) {{
      try {{ return new Set(JSON.parse(localStorage.getItem(key) || "[]")); }}
      catch {{ return new Set(); }}
    }}
    function saveSet(key, set) {{
      try {{ localStorage.setItem(key, JSON.stringify([...set])); }} catch {{}}
    }}
    function escapeHtml(s) {{
      return String(s || "").replace(/[&<>"']/g, m => ({{"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}}[m]));
    }}

    let readIds = loadSet(READ_KEY);
    let savedIds = loadSet(SAVED_KEY);

    function syncReadAndSavedUI() {{
      NEWS_DATA.forEach(item => {{
        const card = document.getElementById("card-" + item.idx);
        const btn = document.getElementById("save-" + item.idx);
        if (card) card.classList.toggle("is-read", readIds.has(item.id));
        if (btn) {{
          const isSaved = savedIds.has(item.id);
          btn.classList.toggle("saved", isSaved);
          btn.textContent = isSaved ? "Kaydedildi" : "Kaydet";
        }}
      }});
      document.getElementById("savedLabel").textContent = "Kaydedilen (" + savedIds.size + ")";
    }}

    function markRead(id) {{
      if (!id) return;
      readIds.add(id);
      saveSet(READ_KEY, readIds);
      syncReadAndSavedUI();
    }}

    function toggleSave(id, idx) {{
      if (savedIds.has(id)) savedIds.delete(id);
      else savedIds.add(id);
      saveSet(SAVED_KEY, savedIds);
      syncReadAndSavedUI();
      showToast(savedIds.has(id) ? "Kaydedilenlere eklendi" : "Kaydedilenlerden çıkarıldı");
      if (viewMode === "saved") applyFilters();
    }}

    function toggleAdmin() {{
      const isAdmin = document.body.classList.contains("is-admin");
      if (isAdmin) {{
        document.body.classList.remove("is-admin");
        localStorage.removeItem(ADMIN_KEY);
        document.getElementById("adminBtn").classList.remove("active");
        showToast("Admin modu kapandı");
        return;
      }}
      const pin = prompt("Admin PIN:");
      if (pin === ADMIN_PIN) {{
        document.body.classList.add("is-admin");
        localStorage.setItem(ADMIN_KEY, "1");
        document.getElementById("adminBtn").classList.add("active");
        showToast("Admin modu açıldı");
      }} else if (pin !== null) {{
        showToast("PIN hatalı");
      }}
    }}

    function stepFont(delta) {{
      fontScale = Math.min(1.24, Math.max(0.9, +(fontScale + delta).toFixed(2)));
      document.documentElement.style.setProperty("--font-scale", fontScale);
    }}

    function getVisibleIndices() {{
      const q = (document.getElementById("search").value || "").trim().toLowerCase();
      return NEWS_DATA
        .filter(item => {{
          const card = document.getElementById("card-" + item.idx);
          if (!card) return false;
          const viewOk = (viewMode !== "saved") || savedIds.has(item.id);
          const catOk = (activeCat === "all") || (card.dataset.cat === activeCat);
          const searchOk = !q || (card.dataset.search || "").includes(q);
          return viewOk && catOk && searchOk;
        }})
        .map(item => item.idx);
    }}

    function updateNavArrows() {{
      const prevBtn = document.getElementById("prevBtn");
      const nextBtn = document.getElementById("nextBtn");
      if (!prevBtn || !nextBtn || activeIdx === null) return;
      const list = getVisibleIndices();
      const pos = list.indexOf(activeIdx);
      prevBtn.disabled = pos <= 0;
      nextBtn.disabled = pos === -1 || pos >= list.length - 1;
    }}

    function stepPlayer(delta) {{
      if (activeIdx === null) return;
      const list = getVisibleIndices();
      const pos = list.indexOf(activeIdx);
      if (pos === -1) return;
      const nextPos = pos + delta;
      if (nextPos >= 0 && nextPos < list.length) openInPlayer(list[nextPos]);
    }}

    function syncHiddenCard() {{
      document.querySelectorAll(".card").forEach(c => c.classList.remove("playing-hidden"));
      if (activeIdx !== null) {{
        const card = document.getElementById("card-" + activeIdx);
        if (card) card.classList.add("playing-hidden");
      }}
    }}

    function openInPlayer(idx) {{
      const item = NEWS_DATA[idx];
      if (!item) return;
      activeIdx = idx;
      markRead(item.id);
      syncHiddenCard();

      const dock = document.getElementById("dockPlayer");
      const stage = document.getElementById("dockStage");

      if (item.video_type === "mp4" && item.video_url) {{
        stage.innerHTML = `<video src="${{escapeHtml(item.video_url)}}" poster="${{escapeHtml(item.image_url || "")}}" controls autoplay playsinline></video>`;
      }} else if (item.video_type === "embed" && item.video_url) {{
        const sep = item.video_url.includes("?") ? "&" : "?";
        stage.innerHTML = `<iframe src="${{escapeHtml(item.video_url)}}${{sep}}autoplay=1" allow="autoplay; encrypted-media" allowfullscreen></iframe>`;
      }} else if (item.image_url) {{
        stage.innerHTML = `<img src="${{escapeHtml(item.image_url)}}" alt="">`;
      }} else {{
        stage.innerHTML = `<div style="display:flex;height:100%;align-items:center;justify-content:center;color:#94a3b8;padding:16px;text-align:center;">Bu haberde gömülü video yok; özet aşağıda.</div>`;
      }}

      document.getElementById("dockCat").textContent = item.category + " • " + item.source + " • " + item.read_minutes + " dk";
      document.getElementById("dockTitle").textContent = item.title;
      document.getElementById("dockSummary").textContent = item.summary;
      document.getElementById("dockTweet").textContent = item.tweet;
      document.getElementById("dockTime").textContent = item.time;
      document.getElementById("dockLink").href = item.url;
      document.getElementById("dockBullets").innerHTML = (item.bullets || []).map(b => `<li>${{escapeHtml(b)}}</li>`).join("");

      updateNavArrows();
      dock.classList.add("open");
      document.getElementById("topbar").classList.remove("hidden-scroll");
      window.scrollTo({{ top: 0, behavior: "smooth" }});
    }}

    function closePlayer() {{
      activeIdx = null;
      syncHiddenCard();
      document.getElementById("dockStage").innerHTML = "";
      document.getElementById("dockPlayer").classList.remove("open");
    }}

    function selectCategory(btn) {{
      activeCat = btn.dataset.cat || "all";
      document.querySelectorAll(".tab").forEach(t => t.classList.remove("active"));
      btn.classList.add("active");
      applyFilters();
    }}

    function setView(mode) {{
      viewMode = mode;
      document.getElementById("navFeed").classList.toggle("active", mode === "all");
      document.getElementById("navSaved").classList.toggle("active", mode === "saved");
      applyFilters();
      scrollTopSmooth();
    }}

    function openSearchBar() {{
      const wrap = document.getElementById("searchWrap");
      document.getElementById("topbar").classList.remove("hidden-scroll");
      wrap.classList.add("open");
      const inp = document.getElementById("search");
      inp.focus();
      document.getElementById("navSearch").classList.add("active");
    }}

    function scrollTopSmooth() {{
      document.getElementById("topbar").classList.remove("hidden-scroll");
      window.scrollTo({{ top: 0, behavior: "smooth" }});
    }}

    function toggleDetails(idx, btn) {{
      const item = NEWS_DATA[idx];
      if (item) markRead(item.id);
      const el = document.getElementById("details-" + idx);
      if (!el) return;
      const open = el.classList.toggle("open");
      if (btn) btn.textContent = open ? "Kapat" : "Detay";
    }}

    function showToast(msg) {{
      const t = document.getElementById("toast");
      t.textContent = msg;
      t.classList.add("show");
      setTimeout(() => t.classList.remove("show"), 1600);
    }}

    function copyTweet(idx) {{
      const item = NEWS_DATA[idx];
      const text = item ? item.tweet : "";
      if (!text) return;
      if (navigator.clipboard && navigator.clipboard.writeText) {{
        navigator.clipboard.writeText(text).then(() => showToast("X taslağı kopyalandı"));
      }} else {{
        const ta = document.createElement("textarea");
        ta.value = text;
        document.body.appendChild(ta);
        ta.select();
        document.execCommand("copy");
        document.body.removeChild(ta);
        showToast("X taslağı kopyalandı");
      }}
    }}

    function applyFilters() {{
      const q = (document.getElementById("search").value || "").trim().toLowerCase();
      document.querySelectorAll(".card").forEach(card => {{
        const id = card.dataset.id;
        const viewOk = (viewMode !== "saved") || savedIds.has(id);
        const catOk = (activeCat === "all") || (card.dataset.cat === activeCat);
        const searchOk = !q || (card.dataset.search || "").includes(q);
        card.style.display = (viewOk && catOk && searchOk) ? "" : "none";
      }});
      syncHiddenCard();
      updateNavArrows();
    }}

    window.addEventListener("scroll", () => {{
      const y = window.scrollY;
      const bar = document.getElementById("topbar");
      if (y > 110 && y > lastScrollY + 8) {{
        bar.classList.add("hidden-scroll");
      }} else if (y < lastScrollY - 8 || y < 60) {{
        bar.classList.remove("hidden-scroll");
      }}
      lastScrollY = y;
    }}, {{ passive: true }});

    if (localStorage.getItem(ADMIN_KEY) === "1") {{
      document.body.classList.add("is-admin");
      document.getElementById("adminBtn").classList.add("active");
    }}
    syncReadAndSavedUI();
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
