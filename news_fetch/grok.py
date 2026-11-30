"""将浏览器已核对的 X 引用卡片附入指定窗口的日报。"""
import json
import re
from datetime import datetime, timedelta
from pathlib import Path

from .core import UTC, parse_time, stamp


POST_URL = re.compile(r"https://x\.com/([A-Za-z0-9_]{1,15})/status/([1-9][0-9]{0,18})")
X_EPOCH = datetime(2010, 11, 4, 1, 42, 54, 657000, tzinfo=UTC)


def supplement_path(directory, end):
    return Path(directory) / ("x-grok-" + end.strftime("%Y%m%dT%H%M%SZ") + ".json")


def import_cards(directory, payload):
    from .report import atomic_write, write_report

    root = Path(directory)
    report = json.loads((root / "latest.json").read_text(encoding="utf-8"))
    start, end = (parse_time(report[k]) for k in ("window_start", "window_end"))
    if parse_time(payload["window_end"]) != end:
        raise ValueError("补采窗口与服务器当前日报不一致")
    if not isinstance(payload["posts"], list):
        raise ValueError("posts 必须为列表")

    path = supplement_path(root, end)
    previous = json.loads(path.read_text(encoding="utf-8")) if path.exists() else []
    posts = {p["source_id"]: p for p in previous}
    outside = 0
    for card in payload["posts"]:
        match = POST_URL.fullmatch(card["url"])
        if not match:
            raise ValueError("需要 X 原帖的作者/status/数字链接")
        author, ident = match.groups()
        published = X_EPOCH + timedelta(milliseconds=int(ident) >> 22)
        if not start <= published < end:
            outside += 1
            continue
        excerpt = card["excerpt"].strip()
        title = card["title_zh"].strip()
        if not title or not excerpt:
            raise ValueError("缺少中文标题或引用卡片原文")
        posts[ident] = {"source_id": ident, "author": author, "url": card["url"],
                        "published_at": stamp(published), "title_zh": title,
                        "excerpt": excerpt, "provenance": "grok-x-card"}
    ordered = sorted(posts.values(), key=lambda p: p["published_at"], reverse=True)
    atomic_write(path, json.dumps(ordered, ensure_ascii=False, indent=2))
    write_report(report, root)
    return {"window_end": stamp(end), "verified_cards": len(ordered), "outside_window": outside}
