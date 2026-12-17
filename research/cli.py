"""Collect evidence, audit duplicates and render local research briefs."""
import argparse
from datetime import datetime, timezone
from difflib import SequenceMatcher
from html import escape
import json
from os.path import relpath
from pathlib import Path
import re
from tempfile import mkdtemp
import unicodedata
from urllib.parse import quote
from .sources import CATALOG, collect, safe_url
from .relevance import Scope, folded


ROOT = Path(__file__).resolve().parents[1]
WEB = ROOT / 'web'


def new_report_folder(topic):
    reports = ROOT / 'reports'
    reports.mkdir(exist_ok=True)
    stamp = datetime.now().strftime('%Y%m%d-%H%M%S')
    name = re.sub(r'[^\w-]+', '-', topic)[:32].strip('-_') or 'research'
    return Path(mkdtemp(prefix=f'{stamp}-{name}-', dir=reports))


def normalize(text):
    return re.sub(r'\s+', ' ',unicodedata.normalize('NFC',text)).strip()


def label(text):
    if re.search('可内推|内推码|加我|推广|广告',text):
        return '推广线索'
    if re.search('真假|如何|请问|求问|有没有|怎么样|[吗呢？?]',text):
        return '提问'
    if re.search('听说|据说|有uu补充|朋友说|网传',text):
        return '转述'
    return '待核实'


def audit(rows,allowed):
    groups,seen=[],{}
    for r in rows:
        if r['source'] not in allowed or r['source'] not in CATALOG or not safe_url(r['url']):
            raise ValueError('来源超出范围')
        text=normalize(r['text'] or '')
        key=text if len(text)>=18 else (r['source'],r['id'],text)
        if key not in seen:
            seen[key]=len(groups)
            groups.append(dict(key='E%03d'%(len(groups)+1),kind=label(text),text=text,origins=[],similar=[]))
        g=groups[seen[key]]
        if not any((o['source'],o['id'])==(r['source'],r['id']) for o in g['origins']):
            g['origins'].append({k:v for k,v in r.items() if k!='text'})
    # Bounded candidate comparisons only. Never discard either side of a near match.
    buckets={}
    for g in groups:
        t=g['text'][:300]
        if len(t)<10:
            continue
        candidates={}
        for token in {t[:6],t[-6:]}:
            bucket=buckets.setdefault(token,[])
            candidates.update((p['key'],p) for p in bucket[-20:])
            bucket.append(g)
        for p in candidates.values():
            if SequenceMatcher(None,p['text'][:300],t,autojunk=False).ratio()>=.8:
                p['similar'].append(g['key'])
                g['similar'].append(p['key'])
    return groups


def review(groups,annotations):
    index={(r['source'],r['id']):g for g in groups for r in g['origins']}
    result=[]
    for entry in annotations:
        g=index.get((entry['source'],entry['id']))
        if g and any(o['source']==entry['source'] and o['id']==entry['id'] and
                     o['type']=='公开索引' for o in g['origins']):
            raise ValueError('公开索引摘要不能作为已核查原文')
        if not g or not entry['quote'] or normalize(entry['quote']) not in g['text']:
            raise ValueError('原文缺失或引文不匹配：'+entry['id'])
        result.append(dict(entry,ref=g['key']))
    return result


def sample_stats(report):
    groups=report['evidence']
    rows=[dict(o,text=g['text']) for g in groups for o in g['origins']]
    kinds={}
    for row in rows:
        kinds[row.get('type','未知')]=kinds.get(row.get('type','未知'),0)+1
    posts=len({row['url'] for row in rows if row['source']=='xiaohongshu' and
               row.get('type') not in {'评论','回复'}})
    return dict(by_type=kinds,opened_notes=posts,comments_only=kinds.get('评论',0)+kinds.get('回复',0))


def coverage_rows(report,stats):
    coverage=report.get('coverage',{})
    xhs=coverage.get('xiaohongshu',{})
    history=report.get('history')
    if history is not None:
        return [(r['round'],r['source'],r['query'],r['stage'],r['coverage'].get('status','—'),
                 r['coverage'].get('opened','—'),r['coverage'].get('comments','—'),
                 r.get('included',r['accepted']))
                for r in history]
    if xhs:
        return [('—',report['topic'],xhs['status'],str(xhs.get('opened',0)),
                 str(xhs.get('comments',0)),len(groups))]
    return []


def quote_hits(groups, entries):
    located = {}
    for group in groups:
        for origin in group['origins']:
            if origin['type'] in {'公开索引','站内摘要','索引','实时标题','仅标题'}:
                continue
            located.setdefault((origin['source'], origin['id']), []).append(group)
    hits = set()
    for entry in entries:
        quote = folded(entry.get('quote', ''))
        context = folded(entry.get('context', ''))
        if len(quote) < 6 or not context:
            raise ValueError('反证需要至少 6 个字符的引文及上下文摘录')
        matches = [group for group in located.get((entry.get('source'), entry.get('id')), [])
                   if quote in folded(group['text']) and context in folded(group['text'])]
        if not matches:
            raise ValueError('引文或反证摘录不匹配：' + str(entry.get('id')))
        hits.update(int(group['key'][1:]) for group in matches)
    return sorted(hits)


def md(s):
    return re.sub(r'([\\`*{}\[\]()#+.!|_~-])',r'\\\1',escape(normalize(str(s))))


def render(report,folder):
    folder.mkdir(exist_ok=True,parents=True)
    title=report['topic']
    groups=report['evidence']
    parts=[]
    for n,v in report['coverage'].items():
        fields=[n,v.get('mode'),v['status'],v.get('reason'),v.get('http')]
        summary=' '.join(str(f) for f in fields if f)
        if 'hits' in v:
            summary+=f" 命中 {v['hits']} 篇，选读 {v['opened']} 篇，评论及回复 {v['comments']} 条"
        parts.append(summary+f" 收录 {v.get('count',0)} 条（排除 {v.get('rejected',0)}）")
    stats=' · '.join(parts)
    info=f"{report['time']}  /  {stats}  /  {len(groups)} 组材料"
    caveat='材料数包含提问和推广。相同文本可能来自转载，不能按人数统计。小红书实时检索仅含标题或选读正文与首屏文字评论，历史缓存可混合多次读取。错误或无命中无法证明无人讨论。公开索引为检索摘要整理，不能当作原文引用。'
    stats=sample_stats(report)
    facts=['', '## 采样与范围', '',
           f"本报告引用 {stats['opened_notes']} 篇小红书笔记的标题或正文，另有 {stats['comments_only']} 条评论或回复。"]
    facts_html=['<h2>采样与范围</h2><p>'+escape(facts[-1])+'</p>']
    def table(headers, data):
        facts.extend(['','| '+' | '.join(headers)+' |', '|'+ '---|'*len(headers)])
        facts.extend('| '+' | '.join(md(str(cell)) for cell in row)+' |' for row in data)
        facts_html.append('<table><thead><tr>'+''.join(f'<th scope="col">{escape(h)}</th>' for h in headers)+
                          '</tr></thead><tbody>'+''.join('<tr>'+''.join(
                              f'<td>{escape(str(cell))}</td>' for cell in row)+'</tr>' for row in data)+
                          '</tbody></table>')
    if report.get('history') is not None:
        table(['轮次','来源','查询','阶段','状态','打开笔记','取得评论','最终保留条目'],coverage_rows(report,stats))
        decision=f"当前判断为「{report['next']['decision']}」。剩余预算 {report['next']['remaining']} 轮。"
        facts+=['', decision]
        facts_html.append('<p>'+escape(decision)+'</p>')
        if report.get('matrix'):
            note='计数表示有多少条原帖链接提及该对象。同一原帖可以提到多个对象，计数无法表示好评或独立食客人数。'
            facts+=['', '### 名称出现情况', '', note]
            facts_html.append('<h3>名称出现情况</h3><p>'+escape(note)+'</p>')
            table(['名称',*report['coverage']],[[name,*(counts.get(source,0)
                  for source in report['coverage'])] for name,counts in report['matrix'].items()])
    search_runs = ((r['round'], r['source'], r['coverage']) for r in report['history']) if 'history' in report else (
        ('—', source, coverage) for source, coverage in report['coverage'].items())
    attempts = [(round_id, source, a['backend'], a['query'], a['status'])
                for round_id, source, coverage in search_runs for a in coverage.get('search_attempts', ())]
    if attempts:
        facts.extend(['', '### 搜索后端记录', ''])
        facts_html.append('<h3>搜索后端记录</h3>')
        table(['轮次', '来源', '后端', '实际查询', '状态'], attempts)
    if report.get('counterexamples'):
        facts+=['','### 反证待核对','']
        facts_html.append('<h3>反证待核对</h3>')
        for number in report['counterexamples']:
            ref=f'E{number:03}'
            facts.append(f'- [证据 {ref}](#{ref.lower()})')
            facts_html.append(f'<p><a href="#{ref}">证据 {ref}</a></p>')
    lines=['# '+md(title),'',info,'',caveat,'','## 核查结论','']
    cards=[]
    if report.get('acceptance'):
        acceptance=report['acceptance']
        lines.extend([md(acceptance['conclusion']),'',
                      f"与旧版合并证据相比，本轮新增 {acceptance['new_posts']} 篇已读小红书正文。",''])
        cards.append('<article><b>P1 联网验收</b><p>'+escape(acceptance['conclusion'])+'</p></article>')
        for case in acceptance['comparison']:
            summary=f"{case['rounds']} 次查询，打开 {case['opened']} 篇小红书笔记。{case['finding']}"
            lines.extend([f"### {md(case['name'])}",md(summary),
                          ' '.join(f'[{ref}](#{ref.lower()})' for ref in case['refs']),''])
            links=' '.join(f'<a href="#{ref}">{ref}</a>' for ref in case['refs'])
            cards.append(f"<article><b>{escape(case['name'])}</b><p>{escape(summary)}</p>{links}</article>")
        lines.extend('- '+md(note) for note in acceptance['notes'])
        cards.append('<article><b>验证边界</b><ul>'+''.join(
            f'<li>{escape(note)}</li>' for note in acceptance['notes'])+'</ul></article>')
    if report.get('assessments'):
        from .assessment import FIELDS
        for result in report['assessments']:
            heading=result['question']+' · '+result['grade']
            scope_text='，'.join(FIELDS[field]+' '+value for field,value in result['scope'].items() if value)
            lines.extend(['### '+md(heading),md(result['finding']),md(result['reason']),md(scope_text)])
            card=f"<article><b>{escape(heading)}</b><p>{escape(result['finding'])}</p>"
            card+=f"<p>{escape(result['reason'])}</p><p>适用范围为 {escape(scope_text)}</p>"
            for key,label in [('support','支持证据'),('counter','反证'),('background','背景及范围不符材料')]:
                lines.extend(['',f'**{label}**'])
                card+=f'<h4>{label}</h4>'
                if not result[key]:
                    lines.append('暂无。')
                    card+='<p>暂无。</p>'
                for entry in result[key]:
                    ref=entry['ref']
                    material_scope='，'.join(FIELDS[field]+' '+value
                                           for field,value in entry['scope'].items() if value)
                    stance_note=[] if entry['declared_stance']==entry['stance'] else [
                        '原标为'+entry['declared_stance']+'，经范围检查列为背景']
                    details='。'.join([entry['kind'],*stance_note,*entry['notes'],material_scope or '范围未核实'])
                    lines.append(f'- [{ref}](#{ref.lower()}) {md(details)}')
                    card+=f'<p><a href="#{ref}">{ref}</a> {escape(details)}</p>'
            lines.extend(['','**待核实**',*('- '+md(gap) for gap in result['unverified']),''])
            card+='<h4>待核实</h4><ul>'+''.join(f'<li>{escape(gap)}</li>' for gap in result['unverified'])+'</ul></article>'
            cards.append(card)
    for a in report['claims']:
        ref=a['ref']
        lines.append(f"- **{md(a['label'])}**　{md(a['finding'])} [证据 {ref}](#{ref.lower()})")
        cards.append(f"""<article><b>{escape(a['label'])}</b><p>{escape(a['finding'])}</p>
        <q>{escape(a['quote'])}</q> <a href="#{ref}">{ref} ↘</a></article>""")
    if not cards:
        lines.append('以下为检索材料，尚未逐项核实。')
        cards.append('<p>以下为检索材料，尚未逐项核实。</p>')
    lines+=['','## 材料索引','']
    lines[5:5]=facts
    entries=[]
    for g in groups:
        key=g['key']
        near=' · 近似待对照 '+', '.join(sorted(g['similar'])) if g['similar'] else ''
        heading=key+' · '+g['kind']+near
        lines.extend(['### '+key,'',heading,'',md(g['text'][:220]),''])
        links=[]
        for o in g['origins']:
            desc=f"{o['source']} · {o['type']} · {str(o.get('date') or '未知日期')[:10]} · {o['title'] or o['id']}"
            if o.get('rounds'):
                desc+=' · '+', '.join(o['rounds'])
            lines.append(f"- [{md(desc)}]({o['url']})")
            links.append(f"""<a href="{escape(o['url'])}" target="_blank" rel="noopener noreferrer">{escape(desc)}</a>""")
        lines.append('')
        entries.append(f"""<div id="{key}" class="evidence-entry"><small>{escape(heading)}</small><p>{escape(g['text'][:350])}</p>{'<br>'.join(links)}</div>""")
    template=(WEB/'report.html').read_text(encoding='utf-8-sig')
    try:
        config_url=quote(Path(relpath(ROOT/'theme-config.js', folder)).as_posix())
        theme_config=f'<script src="{config_url}"></script>'
    except ValueError:
        # A relative path is unavailable when the output is on another Windows drive.
        theme_config=''
    fields=dict(title=escape(title),info=escape(info),caveat=escape(caveat),facts=''.join(facts_html),
                cards=''.join(cards),entries=''.join(entries),
                theme=(WEB/'theme.css').read_text(encoding='utf-8-sig'),
                theme_config=theme_config,
                theme_control=(WEB/'theme.js').read_text(encoding='utf-8-sig'))
    html=re.sub(r'@@(\w+)@@',lambda m:fields[m[1]],template)
    outputs=[('report.html',html),('report.md','\n'.join(lines)),
             ('evidence.json',json.dumps(report,ensure_ascii=False,indent=2))]
    for name,body in outputs:
        (folder/name).write_text(body,encoding='utf8')


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('topic')
    parser.add_argument('--sources',nargs='+',required=True)
    parser.add_argument('--online',action='store_true')
    parser.add_argument('--limit',type=int,default=10)
    parser.add_argument('--rss',type=Path)
    parser.add_argument('--index',type=Path,help='Linux.do / 知乎的公开搜索结果 JSON')
    parser.add_argument('--xhs-details',type=int,default=0,help='按标题匹配顺序选读 0 到 5 篇实时笔记')
    parser.add_argument('--scope',type=Path,help='检索结果筛选规则 JSON')
    parser.add_argument('--prior',type=Path,help='本次调查已合并的 evidence.json，跳过已打开的小红书笔记')
    parser.add_argument('--review',type=Path)
    parser.add_argument('--out',type=Path,help='输出目录，默认在 reports 下自动创建')
    args=parser.parse_args()
    if args.out is not None and args.out.exists() and (not args.out.is_dir() or any(args.out.iterdir())):
        parser.error('请选择新的或空的输出目录，避免覆盖历史报告')
    try:
        scope=Scope.load(args.scope) if args.scope else None
        skip=()
        if args.prior:
            from .rounds import read_doc, opened_ids
            prior=read_doc(args.prior)
            if prior.get('scope_kind') not in {'deep-web-research-rounds','astra-rounds'} or 'xiaohongshu' not in prior['coverage']:
                raise ValueError('需要本次调查的小红书多轮合并结果')
            skip=opened_ids(prior)
        rows,coverage=collect(args.topic,args.sources,args.limit,args.online,args.rss,args.index,
                              args.xhs_details,scope,skip)
        groups=audit(rows,args.sources)
        annotations=json.loads(args.review.read_text(encoding='utf-8-sig')) if args.review else []
        claims=review(groups,annotations)
    except ValueError as exc:
        parser.error(str(exc))
    report=dict(topic=args.topic,time=datetime.now(timezone.utc).isoformat(timespec='seconds'),
                coverage=coverage,claims=claims,evidence=groups)
    try:
        folder=args.out if args.out is not None else new_report_folder(args.topic)
        render(report,folder)
    except OSError as exc:
        parser.error(str(exc))
    print(coverage,folder)
    if any(v['status'] in ('error','partial') for v in coverage.values()):
        raise SystemExit(1)


if __name__=='__main__':
    main()
