"""Native search and domain-checked public search results."""
from html import unescape
import json
import re
from urllib.parse import urlsplit

SITES = {
    'linuxdo': r'linux\.do/t/(?:[^/?#]+/)?[0-9]+(?:/[0-9]+)?',
    'zhihu': r'(?:www\.zhihu\.com/(?:question/[0-9]+(?:/answer/[0-9]+)?|(?:answer|tardis/bd/ans)/[0-9]+)|zhuanlan\.zhihu\.com/p/[0-9]+)',
}
DOMAINS = {'zhihu': 'zhihu.com', 'linuxdo': 'linux.do'}
SEARCH_BACKENDS = {'agent', 'playwright', 'manual'}
SEARCH_FAILURES = {
    'tool_unavailable', 'source_unavailable', 'format_error', 'provider_error',
    'permission_denied', 'network_error', 'timeout', 'verification_required',
    'login_required', 'parse_error', 'dependency_missing', 'browser_missing',
    'launch_failed', 'profile_busy', 'interrupted',
}


def post_url(source, value):
    if not isinstance(value, str) or any(c.isspace() or ord(c) < 32 for c in value):
        return None
    try:
        url = urlsplit(value)
        path = url.path.rstrip('/')
        if url.scheme == 'https' and re.fullmatch(SITES[source], url.netloc + path):
            return 'https://' + url.netloc + path
    except ValueError:
        pass
    return None


def normalize_index_rows(source, rows, limit=None):
    results = {}
    for row in rows:
        link = post_url(source, row['url'])
        title = row['title'].strip()
        if link and title and link not in results:
            result = dict(url=link, title=title, snippet=row['snippet'].strip())
            if row.get('date'):
                result['date'] = row['date']
            results[link] = result
            if limit is not None and len(results) >= limit:
                break
    return list(results.values())


def search_attempts(doc, items):
    attempts = doc.get('search', {})
    if not isinstance(attempts, dict) or set(attempts) - items.keys():
        raise ValueError('搜索记录包含未选社区')
    for source, history in attempts.items():
        if not isinstance(history, list) or not 1 <= len(history) <= 3:
            raise ValueError('每个社区需要 1 至 3 条搜索记录')
        for attempt in history:
            if (not isinstance(attempt, dict) or set(attempt) != {'backend', 'query', 'status'}
                    or attempt['backend'] not in tuple(SEARCH_BACKENDS)
                    or attempt['status'] not in ('ok', 'empty', *SEARCH_FAILURES)
                    or not isinstance(attempt['query'], str)
                    or not 1 <= len(attempt['query'].strip()) <= 500):
                raise ValueError('搜索记录格式错误')
    return attempts


def clean(value):
    return unescape(re.sub('<[^>]+>', '', value or '')).strip()


def native(get, name, topic, limit):
    if name == 'linuxdo':
        data = get('https://linux.do/search.json',dict(q=topic))
        titles = {t['id']: clean(t['title']) for t in data['topics']}
        for p in data['posts']:
            tid = p['topic_id']
            url = f"https://linux.do/t/topic/{tid}/{p['post_number']}"
            yield url,titles.get(tid,''),clean(p.get('blurb')),p.get('created_at')
    elif name == 'zhihu':
        data = get('https://www.zhihu.com/api/v4/search_v3',dict(t='general',q=topic,limit=limit))
        for hit in data['data']:
            obj = hit.get('object') or {}
            q = obj.get('question') or {}
            oid = obj.get('id')
            kind = obj.get('type')
            if kind == 'article':
                url = f'https://zhuanlan.zhihu.com/p/{oid}'
            elif kind == 'answer':
                url = f"https://www.zhihu.com/question/{q['id']}/answer/{oid}" if q.get('id') else f'https://www.zhihu.com/answer/{oid}'
            elif kind == 'question':
                url = f'https://www.zhihu.com/question/{oid}'
            else:
                continue
            yield url,clean(q.get('title') or obj.get('title')),clean(obj.get('excerpt')),obj.get('created_time') or obj.get('created')


def load_index(path, topic, selected, *, include_attempts=False):
    if path.stat().st_size > 2_000_000:
        raise ValueError('索引文件超过 2MB')
    doc = json.loads(path.read_text('utf-8-sig'))
    if not isinstance(doc,dict) or doc.get('topic') != topic:
        raise ValueError('索引主题不符')
    items = doc.get('results')
    if not isinstance(items,dict) or set(items) != set(selected).intersection(SITES):
        raise ValueError('索引需要精确覆盖所选社区')
    for rows in items.values():
        if not isinstance(rows,list) or any(not isinstance(r,dict) or
                not all(isinstance(r.get(k),str) for k in ['url','title','snippet'])
                or (r.get('date') is not None and not isinstance(r['date'], str)) for r in rows):
            raise ValueError('索引格式错误')
    attempts = search_attempts(doc, items)
    for source, history in attempts.items():
        rows = items[source]
        normalized = normalize_index_rows(source, rows)
        status = history[-1]['status']
        if (status == 'ok' and not normalized) or (status != 'ok' and rows):
            raise ValueError('最后一次搜索状态与有效索引条目不一致')
        items[source] = normalized
    return (items, attempts) if include_attempts else items


def community(get, name, topic, limit, index):
    if index is None:
        hits = native(get,name,topic,limit)
    else:
        hits = ((r['url'],r['title'],r['snippet'],r.get('date')) for r in index[name])
    seen = set()
    for url,title,snippet,date in hits:
        link = post_url(name, url)
        if not link:
            yield '', '', '', '', None
            continue
        if link not in seen:
            seen.add(link)
            text = snippet if index is not None else snippet or title
            yield urlsplit(link).path,link,title,text,date,dict(type='公开索引' if index is not None else '站内摘要')
