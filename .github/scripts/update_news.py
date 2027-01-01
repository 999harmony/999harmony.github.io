"""トップページの「新着」を更新する。

小説家になろうの公式APIから作品の最新投稿日を取得し、news.json の手動のお知らせと
合わせて新しい順に並べ、index.html の NEWS-START / NEWS-END の間を書き換える。

news.json の書き方（なろう以外のお知らせ用）:
[{"date": "2027-01-31", "site": "カクヨム", "text": "「作品名」を公開しました", "url": "https://..."}]
"""
import html
import json
import re
import sys
import time
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
API = ("https://api.syosetu.com/novelapi/api/"
       "?out=json&lim=100&of=t-n-gf-gl-nt-ga&userid=946989")
LIMIT = 3


def fetch():
    request = urllib.request.Request(API, headers={"User-Agent": "news-updater/1.0"})
    for attempt in range(3):
        try:
            with urllib.request.urlopen(request, timeout=20) as response:
                return json.load(response)
        except (OSError, ValueError) as error:
            print(f"取得失敗 ({attempt + 1}/3): {error}", file=sys.stderr)
            if attempt == 2:
                raise
            time.sleep(5)


def narou_news(data):
    # 先頭の要素は件数なので除く
    for work in data[1:]:
        title = work["title"]
        kind = work.get("noveltype", work.get("novel_type"))
        if kind == 2:
            date, text = work["general_firstup"], f"短編「{title}」を公開しました"
        else:
            date = work["general_lastup"]
            text = f"「{title}」第{work['general_all_no']}話を公開しました"
        yield {"date": date[:10], "site": "小説家になろう", "text": text,
               "url": f"https://ncode.syosetu.com/{work['ncode'].lower()}/"}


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
    data = fetch()
    if len(data) < 2:
        raise SystemExit("作品が0件でした。新着は変更しません")
    items = sorted([*manual_news(ROOT / "news.json"), *narou_news(data)], key=lambda i: i["date"], reverse=True)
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
