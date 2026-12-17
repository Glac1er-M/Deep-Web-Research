"""Live read using the installed read-only xhs-research adapter."""
from pathlib import Path
import importlib.util
import os
import tempfile


class SearchError(Exception):
    pass


def adapter():
    base = Path(os.environ.get("CODEX_HOME", Path.home()/".codex"))
    path = base/"skills/xhs-research/scripts/xhs.py"
    if not path.is_file():
        raise SearchError("xhs_skill_missing")
    spec = importlib.util.spec_from_file_location("deep_web_research_xhs", path)
    api = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(api)
    return api


def live(topic, limit, details, log, scope=None, skip=()):
    if len(topic.strip()) > 80:
        raise SearchError("keyword_too_long")
    api = adapter()
    with tempfile.TemporaryDirectory() as tmp:
        # read_note returns all historical comments in its DB. Isolate this run.
        api.DB = Path(tmp)/"fresh.sqlite3"
        if not api.check_login_status().get("logged_in"):
            raise SearchError("login_required")
        hits = api.search_feeds(topic, limit)
        log.update(hits=len(hits), opened=0, comments=0)
        candidates = hits
        if scope is not None:
            ranked = [(scope.score(hit["title"]), hit) for hit in hits]
            candidates = [hit for score, hit in sorted(
                ((score, hit) for score, hit in ranked if score is not None),
                key=lambda pair: -pair[0])]
            log["filtered_titles"] = len(hits) - len(candidates)
            log["eligible_titles"] = len(candidates)
        log["previously_read"] = 0
        for hit in candidates:
            nid, url, title = hit["id"], hit["url"], hit["title"]
            relevant = scope is not None or all(t in title.casefold() for t in topic.casefold().split())
            previous = nid in skip
            log["previously_read"] += int(previous)
            if not relevant or previous or log["opened"] >= details:
                yield nid,url,title,title,None,dict(type="实时标题")
                continue
            try:
                note = api.get_feed_detail(nid)
            except (RuntimeError,ValueError):
                yield nid,url,title,title,None,dict(type="实时标题")
                raise
            log["opened"] += 1
            title = note["title"] or title
            body = note["body"] or ""
            yield nid,url,title,body or title,note["published_ms"],dict(
                type="实时正文" if body else "仅标题",partial=bool(note["more_comments"]),opened=True)
            for c in note["comments"]:
                log["comments"] += 1
                yield c["id"],url,title,c["body"],c["published_ms"],dict(
                    type="回复" if c["parent_id"] else "评论", parent=c["parent_id"],partial=True)
