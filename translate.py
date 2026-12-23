"""Ameblo 部落格更新 → Gemini 翻譯成繁體中文 → 推播到 Discord / Telegram"""
import json
import os
import re
import sys
import time
import xml.etree.ElementTree as ET
from pathlib import Path

import requests
from bs4 import BeautifulSoup

BLOG_ID = os.environ.get("BLOG_ID", "lienel")
RSS_URL = f"https://rssblog.ameba.jp/{BLOG_ID}/rss20.xml"
STATE_FILE = Path(__file__).with_name("state.json")

GEMINI_KEY = os.environ.get("GEMINI_API_KEY", "")
GEMINI_MODEL = os.environ.get("GEMINI_MODEL") or "gemini-3.5-flash"
DISCORD_WEBHOOK = os.environ.get("DISCORD_WEBHOOK_URL", "")
TG_TOKEN = os.environ.get("TELEGRAM_BOT_TOKEN", "")
TG_CHAT = os.environ.get("TELEGRAM_CHAT_ID", "")

UA = {"User-Agent": "Mozilla/5.0 (ameblo-translator)"}
ENTRY_RE = re.compile(rf"https?://ameblo\.jp/{re.escape(BLOG_ID)}/entry-\d+\.html")

PROMPT = """把下面這篇日本偶像（Lienel）的部落格文章翻成台灣用語的繁體中文。
規則：
- 語氣自然、口語、貼近成員原本的活潑或撒嬌語氣，像粉絲翻譯一樣，不要翻得生硬。
- 固定名詞與暱稱對照（請嚴格遵守）：
  - 「リック」「りっく」保留日文原文不翻譯（包含璃空自創的りっく語尾梗，例如：頑張りっく→努力りっく、むずかしりっく→難りっく、嬉しりっく→開心りっく、びっくりっく→嚇死りっく、大変りっく→辛苦りっく、守りっく→守護りっく）。
  - 「りく」保留原文「りく」（例如：りくちゃん）。
  - 「しゅんにー」保留原文「しゅんにー」。
  - 「さね」保留原文「さね」。
  - 「芳賀ちゃん」保留原文「芳賀ちゃん」。
  - 「ミロ」保留原文「ミロ」。
  - 其他人名保持原本漢字（如：近藤駿太、森田璃空、武田創世），粉絲名「Lien」及「EBiDAN」等團名保留原文。
- 片假名品牌、商品、作品或流行詞（如：メロジョイ 這類專有名詞）保留日文片假名原文，不要硬翻或改寫成英文。
- 常用招呼語：こんばんは→晚安、リリイベ→發行紀念活動、したっけね→那就先這樣囉。
- 語氣詞規定：
  - 句尾單獨出現的關西腔「ねん」可視情況保留原文（例如：有同款ねん、了ねん！）。
  - 「ね」或接續其他文法變化的用法（例如：ねんけど）則必須自然翻譯成「呢」「喔」「啊」「吧」「啦」或視情況直接省略。
  - 無論哪一種，都禁止翻成「捏」。
- 保留原文所有的 emoji、顏文字（如 ᵕ̈、(。'-')(。,_,) 等）以及句尾的「笑」（不要改寫成「哈哈」或「（笑）」）。
- 保留原文的換行與對話節奏，但連續空行最多一行。
- 只輸出翻譯後的文字，不要加上「標題：」「內文：」等標籤，也不要加任何前言或說明。

標題：{title}

內文：
{body}"""


def load_state():
    if STATE_FILE.exists():
        return json.loads(STATE_FILE.read_text(encoding="utf-8"))
    return {"seen": []}


def save_state(state):
    state["seen"] = state["seen"][-200:]
    STATE_FILE.write_text(json.dumps(state, ensure_ascii=False, indent=2), encoding="utf-8")


def fetch_entries():
    r = requests.get(RSS_URL, headers=UA, timeout=30)
    r.raise_for_status()
    root = ET.fromstring(r.content)
    entries = []
    for item in root.iter("item"):
        link = (item.findtext("link") or "").strip()
        if not ENTRY_RE.match(link):  # 跳過 RSS 裡的廣告
            continue
        entries.append({"title": (item.findtext("title") or "").strip(), "link": link})
    return entries  # 新 → 舊


def clean_text(text):
    text = re.sub(r"[⁠-⁤​﻿]", "", text)  # 去掉 ⁡ 這類隱形字元
    lines = [ln.strip() for ln in text.splitlines()]
    text = "\n".join(lines)
    return re.sub(r"\n{3,}", "\n\n", text).strip()


def fetch_body(url):
    r = requests.get(url, headers=UA, timeout=30)
    r.raise_for_status()
    soup = BeautifulSoup(r.text, "html.parser")
    node = soup.select_one('[data-uranus-component="entryBody"]') or soup.select_one("#entryBody")
    if node is None:
        raise RuntimeError(f"找不到文章內文：{url}")
    for br in node.find_all("br"):
        br.replace_with("\n")
    for block in node.find_all(["p", "div"]):
        block.append("\n")
    images = [img.get("src") for img in node.find_all("img") if img.get("src", "").startswith("http")]
    images = [u for u in images if "emoji" not in u and "stat100" not in u]
    return clean_text(node.get_text()), images


API_BASE = "https://generativelanguage.googleapis.com/v1beta"
SKIP_WORDS = ("lite", "image", "tts", "live", "audio", "preview", "exp", "embedding", "computer", "robotics")


def pick_model():
    """目前的模型不能用時，自動挑一個可用的最新 Flash 模型"""
    r = requests.get(f"{API_BASE}/models", headers={"x-goog-api-key": GEMINI_KEY},
                     params={"pageSize": 1000}, timeout=30)
    r.raise_for_status()
    names = []
    for m in r.json().get("models", []):
        name = m["name"].removeprefix("models/")
        if ("generateContent" in m.get("supportedGenerationMethods", [])
                and "flash" in name and not any(w in name for w in SKIP_WORDS)):
            names.append(name)
    if not names:
        raise RuntimeError("找不到可用的 Gemini Flash 模型")
    ver = lambda n: [int(x) for x in re.findall(r"\d+", n)]
    names.sort(key=ver, reverse=True)
    print("改用模型：", names[0])
    return names[0]


def translate(title, body):
    global GEMINI_MODEL
    payload = {
        "contents": [{"parts": [{"text": PROMPT.format(title=title, body=body)}]}],
        "generationConfig": {"temperature": 0.3},
    }
    for attempt in range(4):
        url = f"{API_BASE}/models/{GEMINI_MODEL}:generateContent"
        r = requests.post(url, headers={"x-goog-api-key": GEMINI_KEY}, json=payload, timeout=120)
        if r.status_code == 404:
            GEMINI_MODEL = pick_model()
            continue
        if r.status_code in (429, 500, 503):
            time.sleep(20 * (attempt + 1))
            continue
        r.raise_for_status()
        parts = r.json()["candidates"][0]["content"]["parts"]
        return clean_text("".join(p.get("text", "") for p in parts))
    r.raise_for_status()


def chunks(text, size):
    out, buf = [], ""
    for line in text.split("\n"):
        while len(line) > size:
            out.append(line[:size])
            line = line[size:]
        if len(buf) + len(line) + 1 > size:
            out.append(buf)
            buf = ""
        buf += line + "\n"
    if buf.strip():
        out.append(buf)
    return out


def notify(title, link, translated, images):
    header = f"📝 {title}\n{link}\n\n"
    footer = ("\n\n🖼 " + images[0]) if images else ""
    message = header + translated + footer
    sent = False
    if DISCORD_WEBHOOK:
        # 文章連結用 <> 包起來，Discord 就不會再顯示一次預覽圖
        dc_message = f"📝 {title}\n<{link}>\n\n" + translated + footer
        for part in chunks(dc_message, 1900):
            requests.post(DISCORD_WEBHOOK, json={"content": part}, timeout=30).raise_for_status()
            time.sleep(1)
        sent = True
    if TG_TOKEN and TG_CHAT:
        api = f"https://api.telegram.org/bot{TG_TOKEN}/sendMessage"
        for part in chunks(message, 4000):
            requests.post(api, json={"chat_id": TG_CHAT, "text": part,
                                     "disable_web_page_preview": True}, timeout=30).raise_for_status()
            time.sleep(1)
        sent = True
    if not sent:
        print(message)


def main():
    if not GEMINI_KEY:
        sys.exit("缺少 GEMINI_API_KEY")
    state = load_state()
    entries = fetch_entries()
    first_run = not state["seen"]
    if first_run:
        # 第一次執行：只翻最新一篇當測試，其餘標記為已讀
        state["seen"] = [e["link"] for e in entries[1:]][::-1]
        new = entries[:1]
    else:
        new = [e for e in entries if e["link"] not in state["seen"]]

    for e in reversed(new):  # 舊 → 新依序推播
        body, images = fetch_body(e["link"])
        translated = translate(e["title"], body)
        notify(e["title"], e["link"], translated, images)
        state["seen"].append(e["link"])
        save_state(state)
        print("已推播：", e["title"])

    save_state(state)
    if not new:
        print("沒有新文章")


if __name__ == "__main__":
    main()
