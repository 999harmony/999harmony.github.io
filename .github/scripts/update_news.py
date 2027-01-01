"""トップページの「新着」を更新する。

小説家になろうが公開している作者別の更新情報（Atomフィード）から自作品の更新を読み、
news.json の手動のお知らせと合わせて新しい順に並べ、index.html の NEWS-START /
NEWS-END の間を書き換える。フィードから古い更新が消えても表示を保てるよう、
作品ごとの最新の更新を news-auto.json に控える（自動で書き換わるので編集しない）。

news.json の書き方（なろう以外のお知らせ用）:
[{"date": "2027-01-31", "site": "カクヨム", "text": "「作品名」を公開しました", "url": "https://..."}]
"""
import html
import json
import re
import sys
import time
import urllib.request
import xml.etree.ElementTree as ElementTree
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
FEED = "https://api.syosetu.com/writernovel/946989.Atom"
ATOM = "{http://www.w3.org/2005/Atom}"
LIMIT = 3


def fetch():
    request = urllib.request.Request(FEED, headers={"User-Agent": "news-updater/1.0"})
    for attempt in range(3):
        try:
            with urllib.request.urlopen(request, timeout=20) as response:
                return ElementTree.fromstring(response.read())
        except (OSError, ElementTree.ParseError) as error:
            print(f"取得失敗 ({attempt + 1}/3): {error}", file=sys.stderr)
            if attempt == 2:
                raise
            time.sleep(5)


def narou_news(feed):
    """作品ごとに最新の更新を1件だけ返す。"""
    latest = {}
    for entry in feed.iter(ATOM + "entry"):
        raw = entry.findtext(ATOM + "title", "")
        url = entry.find(ATOM + "link").get("href")
        # 例: 連載作品[作品名-エピソード名](エピソード17)
        serial = re.fullmatch(r"連載作品\[(.*?)-(.*)\]\(エピソード(\d+)\)", raw)
        if serial:
            text = f"「{serial[1]}」第{serial[3]}話「{serial[2]}」を公開しました"
        else:
            single = re.fullmatch(r"[^\[]*作品\[(.*)\]", raw)
            text = f"「{single[1] if single else raw}」を公開しました"
        item = {"date": entry.findtext(ATOM + "published", "")[:10],
                "site": "小説家になろう", "text": text, "url": url}
        work = re.search(r"/(n\w+)/", url)[1]
        if work not in latest or item["date"] > latest[work]["date"]:
            latest[work] = item
    return latest


def manual_news(path):
    """書式に誤りのある項目は警告して飛ばし、ほかの新着の更新は続ける。"""
    try:
        entries = json.loads(path.read_text(encoding="utf-8"))
    except ValueError as error:
        print(f"::warning::news.json を読めません: {error}")
        return
    for entry in entries:
        try:
            year, month, day = map(int, re.split(r"[-/.]", entry["date"]))
            item = {"date": datetime(year, month, day).strftime("%Y-%m-%d")}
            item.update({key: entry[key] for key in ("site", "text", "url")})
            if not item["url"].startswith("https://"):
                raise ValueError("url は https:// で始めてください")
        except (KeyError, TypeError, ValueError, AttributeError) as error:
            print(f"::warning::news.json の項目を飛ばしました ({error!r}): {entry}")
            continue
        yield item


def render(items):
    lines = ['    <ul class="news-list">']
    for item in items:
        date, site, text, url = (html.escape(item[k]) for k in ("date", "site", "text", "url"))
        lines.append(
            f'      <li><a href="{url}" target="_blank" rel="noopener" class="news-item">'
            f'<time datetime="{date}">{date.replace("-", ".")}</time>'
            f'<span class="badge">{site}</span>'
            f'<span class="news-text">{text}</span></a></li>')
    lines.append("    </ul>")
    return "\n".join(lines)


def replace_once(path, pattern, text):
    with open(path, encoding="utf-8", newline="") as file:
        before = file.read()
    after, count = re.subn(pattern, lambda m: m[1] + text + m[2], before, flags=re.S)
    if count != 1:
        raise SystemExit(f"{path.name}: 書き換える場所が見つかりません")
    if after == before:
        return False
    with open(path, "w", encoding="utf-8", newline="") as file:
        file.write(after)
    return True


def main():
    store = ROOT / "news-auto.json"
    auto = json.loads(store.read_text(encoding="utf-8")) if store.exists() else {}
    auto.update(narou_news(fetch()))
    store.write_text(json.dumps(auto, ensure_ascii=False, indent=2, sort_keys=True) + "\n",
                     encoding="utf-8")
    items = sorted([*manual_news(ROOT / "news.json"), *auto.values()], key=lambda i: i["date"], reverse=True)
    if replace_once(ROOT / "index.html", r"(<!-- NEWS-START -->\r?\n).*?(\r?\n *<!-- NEWS-END -->)",
                    render(items[:LIMIT])):
        today = datetime.now(timezone(timedelta(hours=9))).strftime("%Y-%m-%d")
        replace_once(ROOT / "sitemap.xml",
                     r"(<loc>https://999harmony\.github\.io/</loc>\s*<lastmod>)[^<]*(</lastmod>)", today)
        print("新着を更新しました")
    else:
        print("変更なし")


if __name__ == "__main__":
    main()
