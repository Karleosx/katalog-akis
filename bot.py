import re
import html
import json
import urllib.parse
import urllib.request

EMOJI_PATTERN = re.compile(
    "["
    "\U0001F300-\U0001FAFF"
    "\U00002700-\U000027BF"
    "\U00002600-\U000026FF"
    "\uFE0F"
    "]+",
    flags=re.UNICODE,
)

def temizle_metin(metin: str) -> str:
    if not metin:
        return ""
    metin = html.unescape(str(metin))
    metin = re.sub(r"<[^>]+>", " ", metin)
    metin = EMOJI_PATTERN.sub("", metin)
    metin = re.sub(r"\s+", " ", metin).strip()
    return metin

def turkceye_cevir(metin: str, kaynak_dil: str = "auto") -> str:
    metin = temizle_metin(metin)
    if not metin:
        return ""
    # Ücretsiz MyMemory çeviri ucu (kısa metinlerde pratik; kota aşımında orijinale düşer)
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
