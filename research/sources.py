"""All network access is confined to explicitly selected, fixed search endpoints."""
from .community import SEARCH_FAILURES, SITES, community, load_index
from .live_xhs import live, SearchError
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import re
import sqlite3
from urllib.parse import urlencode, urlsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener
import xml.etree.ElementTree as ET

CATALOG = json.loads(Path(__file__).with_name('sources.json').read_text('utf-8-sig'))
ONLINE = {'github', 'hackernews', 'v2ex'}
BLOCKED = ('x.com', 'twitter.com', 't.co', 'twimg.com', 'x.ai', 'xquik.com', 'trends24.in')


def safe_url(url):
    try:
        u = urlsplit(url)
        host = (u.hostname or '').lower().rstrip('.').encode('idna').decode()
        return (u.scheme == 'https' and bool(host) and not u.username and
                re.fullmatch(r'[a-z0-9.-]+',host) is not None and
                not any(host == d or host.endswith('.'+d) for d in BLOCKED) and
                not re.search(r'[\s\\<>()"\x00-\x1f]', url))
    except (ValueError,UnicodeError):
        return False


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self,*a,**kw):
        return None


def get(url,params):
    request = Request(url+'?'+urlencode(params),headers={'User-Agent':'Deep-Web-Research/0.4'})
    with build_opener(NoRedirect()).open(request,timeout=14) as response:
        return json.loads(response.read(4_000_000))


def public(name,topic,limit):
    if name == 'github':
        payload = get('https://api.github.com/search/repositories',dict(q=topic,per_page=limit))
        for r in payload['items']:
            yield str(r['id']),r['html_url'],r['full_name'],r.get('description') or '',r.get('created_at')
    elif name == 'hackernews':
        payload = get('https://hn.algolia.com/api/v1/search',dict(query=topic,tags='story',hitsPerPage=limit))
        for r in payload['hits']:
            nid = str(r['objectID'])
            link='https://news.ycombinator.com/item?id='+nid
            if not nid.isdigit() or (r.get('url') and not safe_url(r['url'])):
                link=''  # Count rejected destinations centrally, without retaining them.
            yield nid,link,r.get('title') or '',r.get('story_text') or '',r.get('created_at')
    elif name == 'v2ex':
        payload = get('https://www.sov2ex.com/api/search',dict(q=topic,size=limit,sort='created'))
        for hit in payload['hits']:
            r=hit['_source']
            nid=str(r.get('id') or hit.get('_id'))
            if nid.isdigit():
                yield nid,'https://www.v2ex.com/t/'+nid,r.get('title') or '',r.get('content') or '',r.get('created')
    else:
        raise ValueError('unsupported source')


def local_rss(path):
    if not path or path.stat().st_size > 4_000_000:
        raise ValueError('请提供 4 MB 以内的本地 RSS 文件')
    xml = path.read_bytes().decode('utf-8-sig')
    if '<!DOCTYPE' in xml.upper():
        raise ValueError('不支持 DTD')
    for item in ET.fromstring(xml).iterfind('./channel/item'):
        link=item.findtext('link','')
        yield item.findtext('guid') or link,link,item.findtext('title',''),item.findtext('description',''),item.findtext('pubDate')


def xhs(topic, limit):
    local_appdata = os.environ.get('LOCALAPPDATA')
    if not local_appdata:
        raise SearchError('xhs_cache_missing')
    path = Path(local_appdata) / 'JobFinderXHS/reviews.sqlite3'
    if not path.is_file():
        raise SearchError('xhs_cache_missing')
    db=sqlite3.connect(path.as_uri()+'?mode=ro',uri=True)
    try:
        for nid,title,body,stamp,more in db.execute(
                'SELECT id,title,body,published_ms,more_comments FROM notes JOIN matches ON id=note_id '
                'WHERE keyword=? AND read_at IS NOT NULL ORDER BY read_at DESC LIMIT ?', (topic,limit)):
            url='https://www.xiaohongshu.com/explore/'+nid
            yield nid,url,title,body,stamp,dict(type='正文',partial=bool(more))
            for cid,text,date,parent in db.execute(
                    'SELECT id,body,published_ms,parent_id FROM comments WHERE note_id=? ORDER BY published_ms,id',(nid,)):
                yield cid,url,title,text,date,dict(type='回复' if parent else '评论',parent=parent,partial=True)
    finally:
        db.close()


def collect(topic,selected,limit=10,online=False,rss=None,index_path=None,xhs_details=0,scope=None,skip=()):
    selected=list(dict.fromkeys(selected))
    if not topic.strip() or not selected or not 1 <= limit <= 20:
        raise ValueError('需要主题、至少一个信源和 1–20 的数量限制')
    if not 0 <= xhs_details <= min(5,limit) or (xhs_details and ('xiaohongshu' not in selected or not online)):
        raise ValueError('实时详情需要 --online 和小红书，篇数不得超过 5 或 limit')
    if index_path and not set(selected).intersection(SITES):
        raise ValueError('未选择索引对应的社区')
    for n in selected:
        if n not in CATALOG or CATALOG[n]=='planned':
            raise ValueError('未知或未接入的信源：'+n)
        if (n in ONLINE or (n in SITES and not index_path)) and not online:
            raise ValueError('联网检索需明确指定 --online')
    index,attempts=load_index(index_path,topic,selected,include_attempts=True) if index_path else (None,{})
    records,log=[],{}
    for n in selected:
        batch=[]
        rejected=0
        stats={}
        try:
            if n in SITES:
                stats['mode']='公开索引导入' if index is not None else '站内搜索'
                if n in attempts:
                    stats['search_attempts'] = attempts[n]
                    latest = attempts[n][-1]
                    stats['backend'] = latest['backend']
                    if latest['status'] in SEARCH_FAILURES:
                        raise SearchError(latest['status'])
                rows=community(get,n,topic,limit,index)
            elif n=='xiaohongshu':
                stats['mode']='实时' if online else '历史缓存'
                rows=live(topic,limit,xhs_details,stats,scope,skip) if online else xhs(topic,limit)
            else:
                rows=local_rss(rss) if n=='rss' else public(n,topic,limit)
            for key,url,title,text,date,*meta in rows:
                check_topic=n!='xiaohongshu' or (online and meta[0]['type']=='实时标题')
                matches = not check_topic or (
                    scope.score(title+' '+text) is not None if scope is not None else
                    all(t in (title+' '+text).casefold() for t in topic.casefold().split()))
                if not safe_url(url) or not matches:
                    rejected+=1
                    continue
                if isinstance(date,(int,float)):
                    date=datetime.fromtimestamp(date/(1000 if date>1e11 else 1),timezone.utc).isoformat()
                batch.append(dict(source=n,id=key,url=url,title=title,text=text,date=date,
                                  **(meta[0] if meta else dict(type='索引'))))
                if n!='xiaohongshu' and len(batch)>=limit:
                    break
            stats['status']='ok' if batch else 'empty'
        except Exception as e:
            reason=type(e).__name__
            if isinstance(e,SearchError) or str(e) in {
                'login_required','verification_required','reader_timeout','page_unavailable',
                'no_search_data','reader_failed','xhs_windows_required','xhs_setup_required','xhs_profile_busy'
            }:
                reason=str(e)
            stats.update(status='partial' if batch else 'error',reason=reason,http=getattr(e,'code',None))
        records.extend(batch)
        log[n]=dict(stats,count=len(batch),rejected=rejected)
    return records,log
