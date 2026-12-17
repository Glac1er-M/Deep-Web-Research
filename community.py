"""Native search and domain-checked public search results."""
from html import unescape
import json
import re
from urllib.parse import urlsplit

SITES = {
    'linuxdo': r'linux\.do/t/(?:[^/?#]+/)?[0-9]+(?:/[0-9]+)?',
    'zhihu': r'(?:www\.zhihu\.com/(?:question/[0-9]+(?:/answer/[0-9]+)?|(?:answer|tardis/bd/ans)/[0-9]+)|zhuanlan\.zhihu\.com/p/[0-9]+)',
}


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


def load_index(path, topic, selected):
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
                not all(isinstance(r.get(k),str) for k in ['url','title','snippet']) for r in rows):
            raise ValueError('索引格式错误')
    return items


def community(get, name, topic, limit, index):
    if index is None:
        hits = native(get,name,topic,limit)
    else:
        hits = ((r['url'],r['title'],r['snippet'],None) for r in index[name])
    seen = set()
    for url,title,snippet,date in hits:
        try:
            u = urlsplit(url)
            path = u.path.rstrip('/')
            ok = u.scheme == 'https' and re.fullmatch(SITES[name],u.netloc+path)
        except ValueError:
            ok = False
        if not ok:
            yield '', '', '', '', None
            continue
        link = 'https://'+u.netloc+path
        if link not in seen:
            seen.add(link)
            yield path,link,title,snippet or title,date,dict(type='公开索引' if index is not None else '站内摘要')
