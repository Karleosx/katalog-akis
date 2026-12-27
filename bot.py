import hashlib
import html
import json
import os
import re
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

MAX_ITEMS = 40
MAX_PER_FEED = 12

EMOJI_PATTERN = re.compile(
    "["
    "\U0001F300-\U0001FAFF"
    "\U00002700-\U000027BF"
    "\U00002600-\U000026FF"
    "\uFE0F"
    "]+",
    flags=re.UNICODE,
)

TURKISH_CHARS = set("çğıöşüÇĞİÖŞÜ")


def temizle_metin(metin: str) -> str:
    if not metin:
        return ""
    metin = html.unescape(str(metin))
    metin = re.sub(r"<[^>]+>", " ", metin)
    metin = EMOJI_PATTERN.sub("", metin)
    metin = re.sub(r"\s+", " ", metin).strip()
    return metin


def turkce_gibi_mi(metin: str) -> bool:
    if not metin:
        return True
    tr_sayisi = sum(1 for ch in metin if ch in TURKISH_CHARS)
    return tr_sayisi >= 3


def turkceye_cevir(metin: str, kaynak_dil: str = "auto") -> str:
    metin = temizle_metin(metin)
    if not metin or turkce_gibi_mi(metin):
        return metin
    q = urllib.parse.quote(metin[:480])
    url = f"https://api.mymemory.translated.net/get?q={q}&langpair={kaynak_dil}|tr"
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
        with urllib.request.urlopen(req, timeout=10) as resp:
            veri = json.loads(resp.read().decode("utf-8"))
            ceviri = veri.get("responseData", {}).get("translatedText", "")
            ceviri = temizle_metin(ceviri)
            if ceviri and "MYMEMORY WARNING" not in ceviri.upper():
                return ceviri
    except Exception:
        pass
    return metin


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

    for node in items[:MAX_PER_FEED]:
        def bul(tag: str) -> str:
            el = node.find(tag)
            if el is None:
                el = node.find(f"{{http://www.w3.org/2005/Atom}}{tag}")
            return (el.text or "") if el is not None else ""

        baslik_ham = temizle_metin(bul("title"))
        link = temizle_metin(bul("link"))
        if not link:
            link_el = node.find("{http://www.w3.org/2005/Atom}link")
            if link_el is not None:
                link = temizle_metin(link_el.attrib.get("href", ""))

        ozet_ham = temizle_metin(bul("description") or bul("summary"))
        tarih_ham = temizle_metin(bul("pubDate") or bul("updated"))

        if not baslik_ham:
            continue

        item_id = hashlib.sha1(f"{link}|{baslik_ham}".encode("utf-8")).hexdigest()[:16]
        baslik = turkceye_cevir(baslik_ham)
        ozet = turkceye_cevir(ozet_ham[:320]) if ozet_ham else ""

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

    yeni_kayitlar = []
    for kategori, kaynak, url in FEEDS:
        gelen = rss_cek(kategori, kaynak, url)
        for item in gelen:
            if item["id"] in seen:
                continue
            seen.add(item["id"])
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
