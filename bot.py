import hashlib
import html
import json
import os
import re
import time
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from datetime import datetime, timezone

FEEDS = [
    ("Teknoloji", "BBC Tech", "https://feeds.bbci.co.uk/news/technology/rss.xml"),
    ("Bilim", "BBC Science", "https://feeds.bbci.co.uk/news/science_and_environment/rss.xml"),
    ("Dünya", "BBC World", "https://feeds.bbci.co.uk/news/world/rss.xml"),
    ("Gündem", "Anadolu Ajansı", "https://www.aa.com.tr/tr/rss/default?cat=guncel"),
]

MAX_ITEMS = 30
MAX_PER_FEED = 8
CEVIRI_ZORUNLU = True  # True: Türkçeye çevrilemeyen yabancı haberi listeye alma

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

TURKISH_CHARS = set("çğıöşüÇĞİÖŞÜ")
CEVIRI_CACHE = {}


def temizle_metin(metin: str) -> str:
    if not metin:
        return ""
    metin = html.unescape(str(metin))
    metin = re.sub(r"<[^>]+>", " ", metin)
    metin = EMOJI_PATTERN.sub("", metin)
    metin = re.sub(r"\s+", " ", metin).strip()
    return metin


def normalize_baslik_key(baslik: str) -> str:
    s = temizle_metin(baslik).lower()
    return re.sub(r"[^a-z0-9çğıöşü]+", "", s)


def turkce_gibi_mi(metin: str) -> bool:
    if not metin:
        return True
    tr_sayisi = sum(1 for ch in metin if ch in TURKISH_CHARS)
    # İngilizce kelimeler ağırlıklıysa False döndür
    en_stop = sum(
        1
        for w in re.findall(r"\b[a-zA-Z]{2,}\b", metin.lower())
        if w in {"the", "and", "for", "with", "from", "that", "this", "after", "says", "new", "in", "of", "to"}
    )
    if tr_sayisi == 0 and en_stop >= 2:
        return False
    return tr_sayisi >= 2


def http_get_json(url: str, timeout: int = 10):
    req = urllib.request.Request(
        url,
        headers={
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36",
            "Accept": "application/json,text/plain,*/*",
        },
    )
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode("utf-8", errors="replace"))


def turkceye_cevir(metin: str) -> tuple[str, bool]:
    """(cevrilmis_metin, basarili_mi) döndürür."""
    metin = temizle_metin(metin)
    if not metin:
        return "", True
    if turkce_gibi_mi(metin):
        return metin, True

    if metin in CEVIRI_CACHE:
        return CEVIRI_CACHE[metin]

    parca = metin[:450]

    # 1. Deneme: Google Translate gtx
    try:
        q = urllib.parse.quote(parca)
        url = f"https://translate.googleapis.com/translate_a/single?client=gtx&sl=auto&tl=tr&dt=t&q={q}"
        data = http_get_json(url, timeout=10)
        if isinstance(data, list) and data and isinstance(data[0], list):
            ceviri = "".join(seg[0] for seg in data[0] if seg and seg[0])
            ceviri = temizle_metin(ceviri)
            if ceviri and ceviri.lower() != parca.lower():
                CEVIRI_CACHE[metin] = (ceviri, True)
                time.sleep(0.25)
                return ceviri, True
    except Exception:
        pass

    # 2. Deneme: MyMemory
    try:
        q = urllib.parse.quote(parca)
        url = f"https://api.mymemory.translated.net/get?q={q}&langpair=en|tr"
        veri = http_get_json(url, timeout=10)
        ceviri = temizle_metin(veri.get("responseData", {}).get("translatedText", ""))
        if ceviri and "MYMEMORY WARNING" not in ceviri.upper() and ceviri.lower() != parca.lower():
            CEVIRI_CACHE[metin] = (ceviri, True)
            time.sleep(0.35)
            return ceviri, True
    except Exception:
        pass

    CEVIRI_CACHE[metin] = (metin, False)
    return metin, False


def json_oku(path: str, default):
    if not os.path.exists(path):
        return default
    try:
        with open(path, "r", encoding="utf-8") as f:
            data = json.load(f)
            return data if isinstance(data, type(default)) else default
    except Exception:
        return default


def rss_cek(kategori: str, kaynak: str, url: str) -> list[dict]:
    kayitlar = []
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
        with urllib.request.urlopen(req, timeout=15) as resp:
            xml_data = resp.read()
        root = ET.fromstring(xml_data)
    except Exception as exc:
        print(f"[UYARI] {kaynak} okunamadi: {exc}")
        return kayitlar

    items = root.findall(".//item")
    if not items:
        items = root.findall(".//{http://www.w3.org/2005/Atom}entry")

    gordugum_feed_baslik = set()
    for node in items:
        if len(kayitlar) >= MAX_PER_FEED:
            break

        def bul(tag: str) -> str:
            el = node.find(tag)
            if el is None:
                el = node.find(f"{{http://www.w3.org/2005/Atom}}{tag}")
            return (el.text or "") if el is not None else ""

        baslik_ham = temizle_metin(bul("title"))
        if not baslik_ham:
            continue

        b_key = normalize_baslik_key(baslik_ham)
        if not b_key or b_key in gordugum_feed_baslik:
            continue
        gordugum_feed_baslik.add(b_key)

        link = temizle_metin(bul("link"))
        if not link:
            link_el = node.find("{http://www.w3.org/2005/Atom}link")
            if link_el is not None:
                link = temizle_metin(link_el.attrib.get("href", ""))

        ozet_ham = temizle_metin(bul("description") or bul("summary"))
        tarih_ham = temizle_metin(bul("pubDate") or bul("updated"))

        baslik, baslik_ok = turkceye_cevir(baslik_ham)
        if CEVIRI_ZORUNLU and not baslik_ok:
            continue

        ozet, _ = turkceye_cevir(ozet_ham[:320]) if ozet_ham else ("", True)
        item_id = hashlib.sha1(f"{link}|{b_key}".encode("utf-8")).hexdigest()[:16]

        kayitlar.append(
            {
                "id": item_id,
                "title": baslik,
                "summary": ozet,
                "content": ozet,
                "category": kategori,
                "source": kaynak,
                "date": tarih_ham or datetime.now(timezone.utc).strftime("%Y-%m-%d"),
                "url": link or "#",
            }
        )
    return kayitlar


def main() -> None:
    mevcut = json_oku("haberler.json", [])
    seen = set(str(x) for x in json_oku("seen_ids.json", []))
    mevcut_basliklar = {normalize_baslik_key(k.get("title", "")) for k in mevcut}

    yeni_kayitlar = []
    for kategori, kaynak, url in FEEDS:
        gelen = rss_cek(kategori, kaynak, url)
        for item in gelen:
            b_key = normalize_baslik_key(item["title"])
            if item["id"] in seen or (b_key and b_key in mevcut_basliklar):
                continue
            seen.add(item["id"])
            if b_key:
                mevcut_basliklar.add(b_key)
            yeni_kayitlar.append(item)

    birlesik = (yeni_kayitlar + mevcut)[:MAX_ITEMS]

    with open("haberler.json", "w", encoding="utf-8") as f:
        json.dump(birlesik, f, ensure_ascii=False, indent=2)

    with open("seen_ids.json", "w", encoding="utf-8") as f:
        json.dump(list(seen)[-500:], f, ensure_ascii=False, indent=2)

    taslak_satirlari = [
        f"{temizle_metin(k['title'])} - {k['url']}"
        for k in birlesik[:10]
        if k.get("url") and k["url"] != "#"
    ]
    with open("x_taslaklar.txt", "w", encoding="utf-8") as f:
        f.write("\n".join(taslak_satirlari) + ("\n" if taslak_satirlari else ""))

    print(f"Yeni eklenen: {len(yeni_kayitlar)} | Toplam haberler.json: {len(birlesik)}")


if __name__ == "__main__":
    main()
