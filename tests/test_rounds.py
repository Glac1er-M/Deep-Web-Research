from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch
import json

from research.cli import audit, render
from research.relevance import Scope
from research.rounds import merge, opened_ids
from research.sources import collect


def note(number, title, text, kind='实时正文', url_number=None):
    return dict(source='xiaohongshu', id=str(number),
                url=f'https://www.xiaohongshu.com/explore/{(url_number or number):024x}',
                title=title,text=text,type=kind)


class RoundTests(TestCase):
    def setUp(self):
        temporary=TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root=Path(temporary.name)
        self.plan=dict(topic='对比',sources=['xiaohongshu'],batches=[])

    def batch(self,query,rows,status='ok',**coverage):
        name=f'{len(self.plan["batches"])}.json'
        doc=dict(topic=query,coverage={'xiaohongshu':dict(status=status,**coverage)},
                 evidence=audit(rows,['xiaohongshu']))
        (self.root/name).write_text(json.dumps(doc),encoding='utf8')
        self.plan['batches'].append(dict(source='xiaohongshu',query=query,stage='discover',file=name))

    @patch('research.live_xhs.adapter')
    def test_filter_and_rank_before_opening(self, adapter):
        api=adapter.return_value
        api.check_login_status.return_value={'logged_in':True}
        api.search_feeds.return_value=[note(1,'示例主题招聘结果',''),note(2,'学习空间',''),
                                       note(3,'学习空间实测',''),note(4,'学习空间体验','')]
        api.get_feed_detail.return_value=dict(title='学习空间体验',body='正文',published_ms=None,
                                              more_comments=False,comments=[])
        scope=Scope(dict(require=[['学习空间','备考空间']],exclude=['招聘'],prefer=['体验','实测']))
        rows,log=collect('示例学习空间',['xiaohongshu'],online=True,xhs_details=1,scope=scope,skip={'3'})
        api.get_feed_detail.assert_called_once_with('4')
        self.assertEqual(log['xiaohongshu']['filtered_titles'],1)
        self.assertEqual(log['xiaohongshu']['previously_read'],1)
        self.assertEqual(len(rows),3)

    def test_merge_upgrades_title_and_preserves_conflicts(self):
        self.batch('初选',[note(1,'对象甲','对象甲','实时标题')])
        self.batch('复查',[note(1,'对象甲','这次体验我觉得结果真的很实用')])
        self.batch('找反证',[note(2,'对象甲','这次体验我觉得结果真的不实用')])
        self.plan['counterexamples']=[dict(source='xiaohongshu',id='2',quote='结果真的不实用',context='这次体验')]
        result=merge(self.plan,self.root)
        self.assertEqual(opened_ids(result),{'1','2'})
        self.assertEqual(len(result['evidence']),2)
        self.assertEqual(result['evidence'][0]['origins'][0]['rounds'],['R01','R02'])
        self.assertEqual([r['included'] for r in result['history']],[0,1,1])
        self.assertEqual(result['counterexamples'],[2])
        render(result,self.root/'report')
        self.assertIn('href="#E002"',(self.root/'report/report.html').read_text('utf8'))

    def test_scope_filters_reply_by_parent(self):
        self.plan['scope']=dict(require=[['学习空间']],exclude=['招聘'])
        self.batch('示例学习空间',[note(1,'示例主题招聘','招聘说明'),note(2,'示例主题招聘','招聘回复','评论',1),
                                note(3,'学习空间','正文体验'),note(4,'学习空间','评论不需要含所有检索词','回复',3)])
        result=merge(self.plan,self.root)
        self.assertEqual(result['history'][0]['filtered'],2)
        self.assertEqual(result['samples']['comments_only'],1)

    def test_stop_and_balance(self):
        self.plan['targets']={'对象甲':[],'对象乙':['对象乙别名']}
        self.batch('查甲',[note(1,'对象甲','这个对象整体比较方便，适合日常使用者')])
        self.batch('又查甲',[note(1,'对象甲','这个对象整体比较方便，适合日常使用者')])
        self.batch('暂无',[note(3,'对象乙','对象乙','实时标题')])
        result=merge(self.plan,self.root)
        self.assertEqual(result['next']['priority'],['对象乙'])
        self.assertEqual(result['next']['stalled'],2)
        self.batch('查乙',[note(4,'对象乙别名','实测后发现该对象使用方式简洁')])
        self.batch('空一',[],status='empty')
        self.batch('空二',[],status='empty')
        self.assertIn('连续两轮',merge(self.plan,self.root)['next']['decision'])

    def test_reject_scope_budget_and_captcha(self):
        self.batch('查',[],status='error',reason='verification_required')
        result=merge(self.plan,self.root)
        self.assertEqual(result['next']['blocked'],['xiaohongshu'])
        self.batch('又查',[])
        with self.assertRaisesRegex(ValueError,'暂停'):
            merge(self.plan,self.root)
        self.plan['budget']=1
        with self.assertRaisesRegex(ValueError,'预算'):
            merge(self.plan,self.root)

    def test_zhihu_reader_path_and_foreign_domain(self):
        path=self.root/'index.json'
        path.write_text(json.dumps(dict(topic='示例主题',results={'zhihu':[
            dict(title='示例主题',snippet='公开讨论',url='https://www.zhihu.com/tardis/bd/ans/55?foo=hi'),
            dict(title='示例主题',snippet='公开讨论',url='https://www.zhihu.com.other.org/tardis/bd/ans/55')]})),
            encoding='utf8')
        rows,log=collect('示例主题',['zhihu'],index_path=path)
        self.assertEqual(len(rows),1)
        self.assertEqual(rows[0]['url'],'https://www.zhihu.com/tardis/bd/ans/55')
        self.assertEqual(log['zhihu']['rejected'],1)
