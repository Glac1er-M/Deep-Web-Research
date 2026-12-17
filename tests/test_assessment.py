from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase

from research.assessment import assess
from research.cli import audit, render


class AssessmentTests(TestCase):
    def setUp(self):
        self.target=dict(entity='甲公司',city='示例市',team='控制组',role='研发',level='初始级',period='2026')
        self.raw=[]
        self.claim=dict(question='使用体验',finding='无法确认该团队的安排',scope=self.target,
                        references=[],unverified=['待核对目标团队使用体验'])

    def evidence(self,key,changes=None,stance='支持',kind='亲历',independence=None,url=None,text=None):
        text=text or '我在该团队的日常工作中，通常按照既定计划处理具体任务并参与项目协作。'
        publisher='zhihu' if kind=='索引摘要' else 'xiaohongshu'
        url=url or f'https://example.org/{key}'
        self.raw.append(dict(source=publisher,id=key,type='公开索引' if kind=='索引摘要' else '实时正文',
                             title='经历',url=url,text=text))
        observed=dict(self.target,**(changes or {}))
        entry=dict(source=publisher,id=key,stance=stance,kind=kind,scope=observed,
                   independence=independence)
        if kind=='亲历':
            entry['quote']=text
        self.claim['references'].append(entry)

    def result(self):
        groups=audit(self.raw,['xiaohongshu','zhihu'])
        return groups,assess(groups,[self.claim])[0]

    def test_all_scope_dimensions(self):
        for field in ['city','team','role','level','period']:
            self.evidence(field,{field:'另一范围'})
        self.evidence('unknown',{'team':None})
        self.evidence('index',kind='索引摘要')
        _,result=self.result()
        self.assertEqual(result['grade'],'证据不足')
        self.assertEqual(len(result['background']),6)
        self.assertEqual(result['support'][0]['notes'],['团队或分店未核实'])
        self.assertFalse(result['support'][0]['direct'])

    def test_conflict_is_preserved_in_all_formats(self):
        self.evidence('yes')
        self.evidence('no',stance='反证',text='我在另一个团队中，任务由不同的人员负责，日常安排也完全不同。')
        groups,result=self.result()
        self.assertEqual(result['grade'],'有分歧')
        self.assertTrue(result['counter'][0]['direct'])
        with TemporaryDirectory() as folder:
            root=Path(folder)
            render(dict(topic='甲公司',time='',coverage={},claims=[],evidence=groups,
                        assessments=[result]),root)
            self.assertIn('href="#E002"',(root/'report.html').read_text('utf8'))
            self.assertIn('待核对目标团队使用体验',(root/'report.md').read_text('utf8'))

    def test_independence_does_not_count_reposts(self):
        self.evidence('post',independence='A')
        self.evidence('repost',independence='B')
        self.assertEqual(self.result()[1]['grade'],'有限支持')
        self.evidence('other',independence='C',text='我在该团队实际参与过多项工作，通常需要依据阶段目标安排协作和任务处理。')
        self.assertEqual(self.result()[1]['grade'],'多份证据支持')

    def test_summary_has_no_quote_and_primary_must_match(self):
        self.evidence('index',kind='索引摘要')
        self.claim['references'][0]['quote']='无根据的引用'
        with self.assertRaisesRegex(ValueError,'索引'):
            self.result()
        self.claim['references'][0].pop('quote')
        self.evidence('body')
        self.claim['references'][1]['quote']='不在原文中的摘录'
        with self.assertRaisesRegex(ValueError,'短摘录'):
            self.result()
