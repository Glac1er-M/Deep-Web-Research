"""Assess how well reviewed evidence fits a specific claim."""
from collections import defaultdict

from .relevance import folded


FIELDS = {'entity':'对象','city':'城市','team':'团队或分店','role':'岗位或场景',
          'level':'职级或人群','period':'时间'}
KINDS = {'亲历','转述','推广','提问','索引摘要'}
NON_PRIMARY = {'公开索引','站内摘要','索引','实时标题','仅标题'}


def scope(value):
    if not isinstance(value,dict) or set(value)-FIELDS.keys() or any(
            item is not None and (not isinstance(item,str) or not item.strip())
            for item in value.values()):
        raise ValueError('适用范围字段无效')
    return {field:value.get(field) for field in FIELDS}


def assess(groups, statements):
    if not isinstance(statements,list):
        raise ValueError('结论清单应为数组')
    lookup = defaultdict(list)
    for group in groups:
        for origin in group['origins']:
            lookup[origin['source'],origin['id']].append((group,origin))
    results = []
    for statement in statements:
        target = scope(statement['scope'])
        if not target['entity']:
            raise ValueError('关键结论必须指明对象')
        focus = statement['question']
        finding = statement['finding']
        gaps = statement['unverified']
        if (not isinstance(focus,str) or not focus.strip() or not isinstance(finding,str)
                or not finding.strip() or not isinstance(gaps,list) or
                any(not isinstance(gap,str) or not gap.strip() for gap in gaps)):
            raise ValueError('缺少结论或待核实项格式错误')
        rows = []
        seen = set()
        for entry in statement['references']:
            key = entry['source'],entry['id']
            stance = entry['stance']
            kind = entry['kind']
            if key in seen or stance not in {'支持','反证','背景'} or kind not in KINDS:
                raise ValueError('材料重复或分类无效')
            independence = entry.get('independence')
            if independence is not None and (not isinstance(independence,str) or not independence.strip()):
                raise ValueError('独立性标记应为经过核对的非空标识')
            seen.add(key)
            matches = lookup.get(key,[])
            if len(matches)!=1:
                raise ValueError(f'材料引用缺失或有歧义：{key}')
            group,origin = matches[0]
            observed = scope(entry['scope'])
            notes = []
            mismatched = False
            for field,label in FIELDS.items():
                if target[field] is not None:
                    if not observed[field]:
                        notes.append(f'{label}未核实')
                    elif folded(target[field])!=folded(observed[field]):
                        notes.append(f'{label}不同')
                        mismatched = True
            if origin['type'] in NON_PRIMARY:
                if kind!='索引摘要' or entry.get('quote'):
                    raise ValueError('索引或标题只能作为背景摘要，不能绑定原文引语')
                notes.append('只有索引或标题')
            elif kind=='亲历':
                quote = folded(entry.get('quote') or '')
                if not 6<=len(quote)<=160 or quote not in folded(group['text']):
                    raise ValueError(f'亲历证据需提供可核对的短摘录：{key}')
            if kind not in {'亲历','索引摘要'}:
                notes.append(f'材料性质为{kind}')
            direct = not notes and stance in {'支持','反证'}
            effective = '背景' if mismatched or origin['type'] in NON_PRIMARY or kind!='亲历' else stance
            rows.append(dict(ref=group['key'],source=key[0],id=key[1],url=origin['url'],
                             declared_stance=stance,stance=effective,kind=kind,scope=observed,
                             direct=direct,notes=notes,independence=independence,quote=entry.get('quote')))
        support = [row for row in rows if row['stance']=='支持']
        opposing = [row for row in rows if row['stance']=='反证']
        background = [row for row in rows if row['stance']=='背景']
        direct_support = [row for row in support if row['direct']]
        roots,refs,independent = set(),set(),set()
        for row in direct_support:
            label = row['independence']
            if label and row['url'] not in roots and row['ref'] not in refs and label not in independent:
                independent.add(label)
                roots.add(row['url'])
                refs.add(row['ref'])
        if not direct_support:
            grade,reason = '证据不足','缺少能完整匹配所声明范围的亲历支持。'
        elif opposing:
            grade,reason = '有分歧','有范围匹配的亲历支持，也有反证或范围尚未完全核实的反向线索。'
        elif len(independent)>=2:
            grade,reason = '多份证据支持','至少两份范围匹配的亲历支持，且已标注来源独立。'
        else:
            grade,reason = '有限支持','有范围匹配的亲历记录，独立来源仍不足。'
        results.append(dict(question=focus,finding=finding,scope=target,grade=grade,reason=reason,
                            support=support,counter=opposing,background=background,unverified=gaps))
    return results
