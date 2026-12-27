from datetime import datetime, timezone
import json
import os
import re
import sys
from urllib.parse import urljoin
from bs4 import BeautifulSoup
import requests

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
if BASE_DIR not in sys.path:
    sys.path.insert(0, BASE_DIR)

from rss_toplayici import fetch_new_items
from site_olustur import build_site

TEST_TEKRAR_OZETLE = False
WORKING_MODEL_CACHE = None

GEMINI_API_KEY = os.getenv("GEMINI_API_KEY", "").strip()
if not GEMINI_API_KEY:
    try:
        from config import GEMINI_API_KEY as CONFIG_KEY
        GEMINI_API_KEY = (CONFIG_KEY or "").strip()
    except ImportError:
        pass

SKIP_MODEL_KEYWORDS = (
    "tts",
    "audio",
    "image",
    "embedding",
    "veo",
    "live",
    "imagen",
    "aqa",
)

PREFERRED_MODELS = [
    "gemini-2.5-flash-lite",
    "gemini-2.5-flash",
    "gemini-flash-latest",
    "gemini-flash-lite-latest",
    "gemini-2.0-flash",
    "gemini-2.0-flash-lite",
]

ALERT_KEYWORDS = [
    "son dakika", "kritik", "acıl", "acil", "seçim", "enflasyon", "merkez bankası",
    "deprem", "ateşkes", "savaş", "yapay zeka", "siber", "faiz", "borsa",
]

HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Linux; Android 14; Mobile) "
        "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0.0.0 Mobile Safari/537.36"
    )
}


def is_text_model(name: str) -> bool:
    low = name.lower()
    return "gemini" in low and not any(k in low for k in SKIP_MODEL_KEYWORDS)


def get_candidate_models(api_key: str) -> list[str]:
    candidates = []
    try:
        resp = requests.get(
            f"https://generativelanguage.googleapis.com/v1beta/models?key={api_key}",
            timeout=20,
        )
        resp.raise_for_status()
        models = resp.json().get("models", [])

        available = []
        for m in models:
            name = (m.get("name") or "").replace("models/", "")
            methods = m.get("supportedGenerationMethods") or []
            if name and "generateContent" in methods and is_text_model(name):
                available.append(name)

        for pref in PREFERRED_MODELS:
            if pref in available and pref not in candidates:
                candidates.append(pref)

        for name in available:
            if name not in candidates:
                candidates.append(name)
    except requests.RequestException as exc:
        print(f"[UYARI] Model listesi alinamadi: {exc}")

    for pref in PREFERRED_MODELS:
        if pref not in candidates and is_text_model(pref):
            candidates.append(pref)

    return candidates


def normalize_youtube_embed(url: str) -> str:
    if not url:
        return ""
    m = re.search(r"(?:youtu\.be/|youtube\.com/(?:watch\?v=|embed/|shorts/))([A-Za-z0-9_-]{6,})", url)
    if m:
        return f"https://www.youtube.com/embed/{m.group(1)}"
    return ""


def verify_image_url(img_url: str) -> str:
    if not img_url or not img_url.startswith(("http://", "https://")):
        return ""
    low = img_url.lower()
    if any(bad in low for bad in ("logo", "icon", "avatar", "sprite", "pixel", "svg", "blank", "1x1")):
        return ""

    try:
        resp = requests.head(img_url, headers=HEADERS, timeout=8, allow_redirects=True)
        if resp.status_code >= 400:
            resp = requests.get(img_url, headers={**HEADERS, "Range": "bytes=0-2048"}, timeout=8, stream=True)
        if resp.status_code >= 400:
            return ""
        ctype = (resp.headers.get("Content-Type") or "").lower()
        if ctype and not ctype.startswith("image/"):
            return ""
        clen = resp.headers.get("Content-Length")
        if clen and clen.isdigit() and int(clen) < 4000:
            return ""
        return img_url
    except requests.RequestException:
        return ""


def extract_media_and_text(url: str, rss_summary: str = "", max_chars: int = 5000) -> dict:
    candidate_images = []
    video_type = ""
    video_url = ""

    if rss_summary:
        rss_soup = BeautifulSoup(rss_summary, "html.parser")
        img = rss_soup.find("img")
        if img and img.get("src"):
            candidate_images.append(urljoin(url, img.get("src").strip()))

    try:
        resp = requests.get(url, headers=HEADERS, timeout=15)
        resp.raise_for_status()
    except requests.RequestException as exc:
        print(f"[UYARI] Sayfa cekilemedi ({url}): {exc}")
        fallback_text = BeautifulSoup(rss_summary or "", "html.parser").get_text(" ", strip=True)
        valid_img = ""
        for cand in candidate_images:
            valid_img = verify_image_url(cand)
            if valid_img:
                break
        return {
            "text": fallback_text[:max_chars].strip(),
            "image_url": valid_img,
            "video_type": "",
            "video_url": "",
        }

    soup = BeautifulSoup(resp.text, "html.parser")

    for attr, val in (("property", "og:image"), ("name", "twitter:image"), ("property", "og:image:secure_url")):
        tag = soup.find("meta", attrs={attr: val})
        if tag and tag.get("content"):
            candidate_images.insert(0, urljoin(url, tag["content"].strip()))

    for attr in ("og:video:secure_url", "og:video", "og:video:url"):
        tag = soup.find("meta", attrs={"property": attr})
        if tag and tag.get("content"):
            v = urljoin(url, tag["content"].strip())
            if ".mp4" in v.lower() or ".m3u8" in v.lower():
                video_type = "mp4"
                video_url = v
                break

    if not video_url:
        for vid in soup.find_all("video"):
            poster = vid.get("poster")
            if poster:
                candidate_images.append(urljoin(url, poster.strip()))
            src = vid.get("src")
            if src:
                video_type = "mp4"
                video_url = urljoin(url, src.strip())
                break
            source_tag = vid.find("source")
            if source_tag and source_tag.get("src"):
                video_type = "mp4"
                video_url = urljoin(url, source_tag["src"].strip())
                break

    if not video_url:
        for iframe in soup.find_all("iframe"):
            src = urljoin(url, (iframe.get("src") or "").strip())
            yt = normalize_youtube_embed(src)
            if yt:
                video_type = "embed"
                video_url = yt
                break

    article = soup.find("article") or soup
    for img in article.find_all("img"):
        src = (img.get("src") or img.get("data-src") or "").strip()
        if src:
            candidate_images.append(urljoin(url, src))

    valid_img = ""
    seen_imgs = set()
    for cand in candidate_images:
        if cand in seen_imgs:
            continue
        seen_imgs.add(cand)
        checked = verify_image_url(cand)
        if checked:
            valid_img = checked
            break

    for tag in soup(["script", "style", "noscript", "header", "footer", "nav", "aside", "form"]):
        tag.decompose()

    container = soup.find("article") or soup
    paragraphs = [
        p.get_text(" ", strip=True)
        for p in container.find_all("p")
        if len(p.get_text(" ", strip=True)) >= 40
    ]

    text = "\n".join(paragraphs)[:max_chars].strip()
    if not text:
        text = BeautifulSoup(rss_summary or "", "html.parser").get_text(" ", strip=True)[:max_chars].strip()

    return {
        "text": text,
        "image_url": valid_img,
        "video_type": video_type,
        "video_url": video_url,
    }


def detect_alerts(text: str) -> list[str]:
    low = text.lower()
    found = []
    for kw in ALERT_KEYWORDS:
        if re.search(rf"\b{re.escape(kw)}\b", low):
            found.append(kw.title())
    return found[:3]


def summarize_news_with_gemini(
    title: str, source: str, url: str, body: str, candidate_models: list[str]
) -> tuple[dict, str]:
    global WORKING_MODEL_CACHE

    if not GEMINI_API_KEY:
        raise RuntimeError(
            "API anahtari bulunamadi. haber_botu klasorundeki config.py dosyasina "
            "GEMINI_API_KEY = \"...\" yazip kaydet."
        )

    prompt = (
        "Asagidaki haberi analiz et ve yalnizca gecerli bir JSON nesnesi dondur.\n"
        "Kurallar:\n"
        "- Kopya ceviri yapma; kendi site yayini icin ozgun, tarafsiz ve akici Turkce kullan.\n"
        "- JSON alanlari: kategori (yalnizca sunlardan biri: Gündem, Dünya, Ekonomi, Teknoloji, Bilim, Spor, Kültür), "
        "ozgun_baslik (string), kisa_ozet (2-3 cumle), "
        "onemli_maddeler (3-5 maddelik detayli liste), x_paylasimi (kaynak belirtmeyen, 240 karakter alti metin).\n\n"
        f"Kaynak: {source}\n"
        f"Orijinal Baslik: {title}\n"
        f"Link: {url}\n"
        f"Tam Metin:\n{body}"
    )

    payload = {
        "contents": [{"parts": [{"text": prompt}]}],
        "generationConfig": {
            "responseMimeType": "application/json",
            "temperature": 0.3,
        },
    }

    ordered_models = []
    if WORKING_MODEL_CACHE:
        ordered_models.append(WORKING_MODEL_CACHE)
    for m in candidate_models:
        if m not in ordered_models:
            ordered_models.append(m)

    last_error = None
    for model_name in ordered_models:
        endpoint = f"https://generativelanguage.googleapis.com/v1beta/models/{model_name}:generateContent"
        try:
            resp = requests.post(
                f"{endpoint}?key={GEMINI_API_KEY}",
                json=payload,
                timeout=60,
            )
        except requests.RequestException as exc:
            last_error = f"{model_name} zaman asimi/ag hatasi: {exc}"
            print(f"[UYARI] {last_error}")
            continue

        if resp.status_code == 404:
            print(f"[UYARI] {model_name} 404 verdi, siradaki deneniyor...")
            continue

        if resp.status_code in (429, 503):
            last_error = f"{model_name} kota/yogunluk ({resp.status_code})"
            print(f"[UYARI] {last_error}, siradaki deneniyor...")
            continue

        try:
            resp.raise_for_status()
        except requests.RequestException as exc:
            last_error = f"{model_name}: {exc} | {resp.text[:200]}"
            print(f"[UYARI] {last_error}")
            continue

        data = resp.json()
        raw_text = (
            data.get("candidates", [{}])[0]
            .get("content", {})
            .get("parts", [{}])[0]
            .get("text", "")
        )

        try:
            parsed = json.loads(raw_text)
        except json.JSONDecodeError:
            parsed = {
                "kategori": "Gündem",
                "ozgun_baslik": title,
                "kisa_ozet": raw_text.strip(),
                "onemli_maddeler": [],
                "x_paylasimi": title[:220],
            }

        WORKING_MODEL_CACHE = model_name
        return parsed, model_name

    raise RuntimeError(f"Hicbir metin modeli yanit vermedi. Son hata: {last_error}")


def run_pipeline(limit_per_feed: int = 2, output_file: str = "ozetli_haberler.json") -> list[dict]:
    items = fetch_new_items(limit_per_feed=limit_per_feed, ignore_seen=TEST_TEKRAR_OZETLE)
    if not items:
        return []

    candidate_models = get_candidate_models(GEMINI_API_KEY)
    print("Metin modelleri:", ", ".join(candidate_models[:6]), "\n")

    results = []
    active_model = ""
    now_iso = datetime.now(timezone.utc).isoformat()

    for item in items:
        extracted = extract_media_and_text(item["link"], rss_summary=item.get("summary", ""))
        source_text = extracted["text"]
        if not source_text:
            continue

        analysis, used_model = summarize_news_with_gemini(
            title=item["title"],
            source=item["source"],
            url=item["link"],
            body=source_text,
            candidate_models=candidate_models,
        )
        active_model = used_model

        combined_for_alerts = " ".join(
            [
                str(analysis.get("ozgun_baslik") or ""),
                str(analysis.get("kisa_ozet") or ""),
                str(item.get("title") or ""),
            ]
        )
        alerts = detect_alerts(combined_for_alerts)

        word_count = len(source_text.split())
        read_minutes = max(1, round(word_count / 190))

        record = {
            "hash": item["hash"],
            "source": item["source"],
            "url": item["link"],
            "original_title": item["title"],
            "used_full_text": bool(source_text),
            "fetched_at": now_iso,
            "read_minutes": read_minutes,
            "alerts": alerts,
            "model": used_model,
            "media": {
                "image_url": extracted["image_url"],
                "video_type": extracted["video_type"],
                "video_url": extracted["video_url"],
            },
            "analysis": analysis,
        }
        results.append(record)

    if active_model:
        print(f"Calisan model: {active_model}\n")

    out_path = os.path.join(BASE_DIR, output_file)
    with open(out_path, "w", encoding="utf-8") as f:
        json.dump(results, f, ensure_ascii=False, indent=2)

    return results


if __name__ == "__main__":
    processed = run_pipeline(limit_per_feed=2)
    print(f"Islenen haber sayisi: {len(processed)}\n")

    for rec in processed:
        analiz = rec["analysis"]
        media = rec.get("media") or {}
        print(f"Kategori: {analiz.get('kategori')}")
        print(f"Baslik: {analiz.get('ozgun_baslik')}")
        print(f"Video: {media.get('video_type') or 'yok'} | Gorsel: {'var' if media.get('image_url') else 'yok'}")
        print(f"Ozet: {analiz.get('kisa_ozet')}")
        print("-" * 40)

    site_yolu = build_site()
    print(f"Site guncellendi: {site_yolu}")
