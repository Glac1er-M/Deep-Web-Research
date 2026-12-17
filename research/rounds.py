"""Merge saved research batches and decide where another search may help."""
import argparse
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path
import sys
from urllib.parse import urlsplit
import json

from .cli import audit, new_report_folder, normalize, render, review, quote_hits, sample_stats
from .community import SITES, post_url
from .relevance import Scope, folded, terms
from .sources import CATALOG, safe_url
import re

TITLE = {'实时标题', '仅标题'}
DISCUSSION = {'评论', '回复'}
SUMMARIES = {'公开索引', '站内摘要', '索引'}
STATUS = {'ok', 'empty', 'error', 'partial'}
WEIGHT = {'实时标题': 0, '仅标题': 0, '公开索引': 1, '站内摘要': 1, '索引': 1}
NO_QUERY = {'tool_unavailable', 'dependency_missing', 'browser_missing', 'launch_failed', 'profile_busy'}


def read_doc(path):
    if path.stat().st_size > 12_000_000:
        raise ValueError('输入文件超过 12 MB')
    value = json.loads(path.read_text('utf-8-sig'))
    if not isinstance(value, dict):
        raise ValueError('输入应为 JSON 对象')
    return value


def origins(doc):
    for group in doc['evidence']:
        for origin in group['origins']:
            yield dict(origin, text=group['text'])


def opened_ids(doc):
    return {row['id'] for row in origins(doc)
            if row['source']=='xiaohongshu' and (row['type']=='实时正文' or row.get('opened'))
            and row['type'] not in DISCUSSION}


def scope_url(source, url):
    if not safe_url(url):
        return False
    parsed = urlsplit(url)
    if source=='xiaohongshu':
        return parsed.netloc=='www.xiaohongshu.com' and re.fullmatch(
            r'/explore/[0-9a-f]{24}', parsed.path) is not None
    if source in SITES:
        return post_url(source, url) is not None
    return True


def identity(row):
    parsed = urlsplit(row['url'])
    if row['source']=='zhihu':
        if re.search(r'/(?:answer|ans)/[0-9]+$',parsed.path):
            return 'zhihu','answer/'+parsed.path.split('/')[-1]
        if 'question/' in parsed.path and row['type'] in DISCUSSION:
            return 'zhihu',row['url'],row['id']
    if row['type'] in DISCUSSION:
        return row['source'],row['url'],row['id']
    return row['source'],row['url']


def merge(plan, root):
    topic = plan['topic']
    selected = plan['sources']
    budget = plan.get('budget',8)
    batches = plan['batches']
    if (not isinstance(topic,str) or not topic.strip() or not isinstance(selected,list)
            or not selected or len(set(selected))!=len(selected) or any(
                source not in CATALOG or CATALOG[source]=='planned' for source in selected)):
        raise ValueError('调查需要主题和明确的已接入信源')
    if type(budget) is not int or not 1 <= budget <= 16 or len(batches)>budget:
        raise ValueError('检索轮次超出本次预算')
    scope = Scope(plan['scope']) if 'scope' in plan else None
    targets = plan.get('targets',{})
    if not isinstance(targets,dict) or len(targets)>8:
        raise ValueError('最多比较 8 个候选对象')
    targets = {name: terms([name]+aliases) for name,aliases in targets.items()
               if isinstance(aliases,list)}
    if len(targets)!=len(plan.get('targets',{})):
        raise ValueError('候选别名应使用数组')
    items,seen,blocked = {},set(),set()
    source_runs = defaultdict(list)
    history, stall, included = [],0,{}
    used = 0
    for index,batch in enumerate(batches,1):
        if set(batch)-{'source','query','stage','file','unavailable'}:
            raise ValueError('轮次包含未知字段')
        source, query = batch['source'],batch['query']
        stage = batch['stage']
        if source not in selected or source in blocked:
            raise ValueError('轮次使用了未授权或因登录验证而暂停的来源')
        key = (source,folded(query))
        if not key[1] or key in seen or stage not in {'discover','followup','countercheck'}:
            raise ValueError('查询重复、为空或阶段无效')
        seen.add(key)
        label = f'R{index:02}'
        if batch.get('unavailable') is True and 'file' not in batch:
            doc = {'evidence': [], 'coverage': {source: {'status':'error','reason':'search_unavailable'}}}
        else:
            if not isinstance(batch.get('file'),str):
                raise ValueError(f'{label} 必须引用原始报告')
            doc = read_doc(root/batch['file'])
            if doc.get('topic')!=query or set(doc['coverage'])!={source} or doc.get('scope_kind'):
                raise ValueError(f'{label} 的主题或信源与原始记录不符')
        coverage = doc['coverage'][source]
        if coverage['status'] not in STATUS:
            raise ValueError(f'{label} 的检索状态无效')
        attempts = coverage.get('search_attempts', ())
        queried = sum(a['backend'] != 'manual' and a['status'] not in NO_QUERY for a in attempts)
        used += max(1, queried)
        if used > budget:
            raise ValueError('检索轮次超出本次预算')
        rows = list(origins(doc))
        if len(rows)>10_000:
            raise ValueError(f'{label} 的材料数超过上限')
        if any(row['source']!=source or not scope_url(source,row['url']) for row in rows):
            raise ValueError(f'{label} 存在范围外链接')
        parents = {row['url'] for row in rows if row['type'] not in DISCUSSION and
                   (scope is None or scope.score(row['title'] if source=='xiaohongshu'
                    else row['title']+' '+row['text']) is not None)}
        known = {normalize(row['text']) for row in items.values()
                 if row['type'] not in TITLE | DISCUSSION}
        added = set()
        kept = 0
        for row in rows:
            if row['url'] not in parents:
                continue
            key = identity(row)
            old = items.get(key)
            rank = WEIGHT.get(row['type'],2)
            if old and rank<=WEIGHT.get(old['type'],2):
                if label not in old['rounds']:
                    old['rounds'].append(label)
                continue
            row['rounds'] = [*(old['rounds'] if old else []),label]
            if old:
                included[old['picked_round']] -= 1
            row['picked_round'] = label
            items[key] = row
            kept += 1
            included[label] = included.get(label,0)+1
            body = normalize(row['text'])
            if row['type'] not in TITLE | DISCUSSION and body and body not in known:
                added.add(body)
        if coverage['status'] in {'ok','empty'}:
            stall = 0 if added else stall+1
        else:
            stall = 0
        if coverage.get('reason') in {'login_required','verification_required'} or any(
            a['backend'] == 'playwright' and a['status'] in {'login_required', 'verification_required', 'permission_denied'}
            for a in attempts
        ):
            blocked.add(source)
        source_runs[source].append(coverage)
        history.append(dict(round=label,source=source,query=query,stage=stage,time=doc.get('time'),
                            coverage=coverage,accepted=kept,filtered=len(rows)-sum(
                                row['url'] in parents for row in rows),new_materials=len(added)))
    coverage = {}
    for source in selected:
        runs = source_runs[source]
        count = sum(row['source']==source for row in items.values())
        if not runs:
            status = '未检索'
        elif any(run['status'] in {'error','partial'} for run in runs):
            status = 'partial' if count or any(run['status'] in {'ok','empty'} for run in runs) else 'error'
        else:
            status = 'ok' if count else 'empty'
        coverage[source] = dict(status=status,count=count,rejected=sum(
            row['filtered'] for row in history if row['source']==source))
    matrix = {}
    for name,aliases in targets.items():
        matches = [row for row in items.values() if row['type'] not in TITLE and any(
            alias in folded(row['title']+' '+row['text']) for alias in aliases)]
        matrix[name] = {source: len({row['url'] for row in matches if row['source']==source})
                        for source in selected}
    missing_sources = [source for source in selected if not source_runs[source]]
    priority = sorted(matrix,key=lambda name: (sum(bool(count) for count in matrix[name].values()),
                                               sum(matrix[name].values())))
    uncovered = [name for name in priority if any(
        not count and source not in blocked for source,count in matrix[name].items())]
    if used>=budget:
        decision = '预算用完'
    elif blocked==set(selected):
        decision = '所有所选信源已暂停'
    elif missing_sources or uncovered:
        decision = '继续补齐信源或候选对象'
    elif stall>=2:
        decision = '连续两轮成功检索未新增正文或摘要'
    else:
        decision = '检查还有没有能改变结论的材料'
    for row in history:
        row['included'] = included.get(row['round'],0)
    groups = audit(items.values(),selected)
    stats = sample_stats({'evidence':groups})
    counterexamples = quote_hits(groups,plan.get('counterexamples',[]))
    return dict(scope_kind='deep-web-research-rounds',topic=topic,time=datetime.now(timezone.utc).isoformat(timespec='seconds'),
                coverage=coverage,evidence=groups,claims=[],history=history,matrix=matrix,samples=stats,counterexamples=counterexamples,
                next=dict(decision=decision,remaining=budget-used,stalled=stall,
                          missing_sources=missing_sources,blocked=sorted(blocked),priority=uncovered))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('manifest',type=Path)
    output = parser.add_mutually_exclusive_group()
    output.add_argument('--out',type=Path)
    output.add_argument('--save',action='store_true',help='在 reports 下自动创建输出目录')
    parser.add_argument('--review',type=Path)
    parser.add_argument('--assessment',type=Path,help='逐条结论与支持、反证、范围和缺口的 JSON')
    args = parser.parse_args()
    try:
        result = merge(read_doc(args.manifest),args.manifest.parent)
        if args.review:
            result['claims'] = review(result['evidence'],json.loads(args.review.read_text('utf-8-sig')))
        if args.assessment:
            from .assessment import assess
            result['assessments'] = assess(result['evidence'],read_doc(args.assessment)['statements'])
        if args.out and args.out.exists():
            raise ValueError('请选择全新的输出目录')
        folder = new_report_folder(result['topic']) if args.save else args.out
        if folder is not None:
            render(result,folder)
    except (OSError,TypeError,ValueError,KeyError) as exc:
        parser.error(str(exc))
    print(json.dumps({key:result[key] for key in ('coverage','history','matrix','next')},
                     ensure_ascii=False,indent=2))
    if args.save:
        print(folder,file=sys.stderr)


if __name__=='__main__':
    main()
