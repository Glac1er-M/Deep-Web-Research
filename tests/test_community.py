import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
from research.sources import collect
from research.cli import audit,review
from research.live_xhs import adapter


class CommunityTests(unittest.TestCase):
    def test_bundled_reader_uses_no_installed_skill_or_persistent_cache(self):
        note_id = 'a' * 24
        feed = {
            'id': note_id, 'noteCard': {'displayTitle': '测试主题'},
            'xsecToken': 'test-navigation-context'
        }
        detail = {
            'note': {'noteId': note_id, 'title': '测试主题', 'desc': '正文'},
            'comments': {'list': [{'id': '1', 'content': '评论'}], 'hasMore': True}
        }
        with TemporaryDirectory() as home, patch.dict(os.environ, {'CODEX_HOME': home, 'LOCALAPPDATA': home}):
            reader = adapter()
            self.assertEqual(Path(reader.__file__).parent.name, 'xiaohongshu')
            with patch('research.live_xhs.adapter', return_value=reader), patch.object(
                reader, 'worker', side_effect=[{'logged_in': True}, {'feeds': [feed]}, detail]
            ) as worker:
                rows, coverage = collect('测试主题', ['xiaohongshu'], online=True, xhs_details=1)
            self.assertEqual([call.args[0] for call in worker.call_args_list], ['status', 'search', 'detail'])
            self.assertEqual([row['type'] for row in rows], ['实时正文', '评论'])
            self.assertEqual(coverage['xiaohongshu']['opened'], 1)
            self.assertNotIn(feed['xsecToken'], json.dumps(rows))
            self.assertFalse(reader.DB.exists())
            self.assertFalse(reader.HOME.exists())

    def test_bundled_reader_stops_at_verification(self):
        reader = adapter()
        with patch('research.live_xhs.adapter', return_value=reader), patch.object(
            reader, 'worker', side_effect=[{'logged_in': True}, RuntimeError('verification_required')]
        ) as worker:
            rows, coverage = collect('测试主题', ['xiaohongshu'], online=True, xhs_details=1)
        self.assertEqual(rows, [])
        self.assertEqual(coverage['xiaohongshu']['reason'], 'verification_required')
        self.assertEqual(worker.call_count, 2)

    def test_offline(self):
        with patch('research.sources.get') as get, patch('research.live_xhs.adapter') as api:
            for name in ['linuxdo','zhihu']:
                with self.assertRaises(ValueError):
                    collect('样例主题',[name])
            for n in [-1,6,21]:
                with self.assertRaises(ValueError):
                    collect('样例主题',['xiaohongshu'],online=True,xhs_details=n)
            get.assert_not_called()
            api.assert_not_called()

    def test_direct(self):
        linux=dict(topics=[dict(id=2,title='样例主题')],posts=[
            dict(topic_id=2,post_number=3,blurb='<b>SQL</b> &amp; test')])
        zhihu=dict(data=[dict(object=dict(type='answer',id=1,question=dict(id=2,title='样例主题'),excerpt='test')),
                         dict(object=dict(type='article',id=3,title='无关'))])
        with patch('research.sources.get',side_effect=[linux,zhihu]):
            rows,log=collect('样例主题',['linuxdo','zhihu'],online=True)
        self.assertEqual(rows[0]['text'],'SQL & test')
        self.assertEqual(rows[0]['url'],'https://linux.do/t/topic/2/3')
        self.assertEqual(rows[1]['url'],'https://www.zhihu.com/question/2/answer/1')
        self.assertEqual(log['zhihu']['rejected'],1)

    def test_index(self):
        with TemporaryDirectory() as d, patch('research.sources.get') as get:
            path=Path(d)/'idx.json'
            links=['https://linux.do/t/topic/1?foo=secret','https://linux.do/t/topic/1',
                   'https://linux.do.other.org/t/topic/1','https://x.com/t/topic/1','https://linux.do@other.org/t/topic/1']
            items=[dict(title='样例主题',snippet='test',url=u) for u in links]
            path.write_text(json.dumps(dict(topic='样例主题',results=dict(linuxdo=items))))
            rows,log=collect('样例主题',['linuxdo'],index_path=path)
            self.assertEqual(len(rows),1)
            self.assertEqual(rows[0]['url'],links[1])
            self.assertEqual(log['linuxdo']['rejected'],3)
            with self.assertRaises(ValueError):
                collect('样例主题',['zhihu'],index_path=path)
            with self.assertRaises(ValueError):
                collect('wrong',['linuxdo'],index_path=path)
            with self.assertRaises(ValueError):
                review(audit(rows,['linuxdo']),[dict(source='linuxdo',id=rows[0]['id'],quote='test')])
            get.assert_not_called()

    @patch('research.live_xhs.adapter')
    def test_live(self,adapter):
        api=adapter.return_value
        api.check_login_status.return_value={'logged_in':True}
        api.search_feeds.return_value=[dict(id=str(i),title=t,url='https://www.xiaohongshu.com/explore/'+str(i))
                                      for i,t in enumerate(['无关','样例主题','样例主题']) ]
        api.get_feed_detail.return_value=dict(title='样例主题',body='内容',published_ms=None,more_comments=True,
            comments=[dict(id='c',body='回复',parent_id='p',published_ms=None)])
        rows,log=collect('样例主题',['xiaohongshu'],online=True,xhs_details=1)
        self.assertEqual([r['type'] for r in rows],['实时正文','回复','实时标题'])
        api.get_feed_detail.assert_called_once_with('1')
        self.assertFalse(api.DB.parent.exists())
        self.assertEqual(log['xiaohongshu']['rejected'],1)
        api.get_feed_detail.side_effect=RuntimeError('verification_required')
        rows,log=collect('样例主题',['xiaohongshu'],online=True,xhs_details=2)
        self.assertEqual(log['xiaohongshu']['status'],'partial')
        self.assertEqual(len(rows),1)
        self.assertEqual(api.get_feed_detail.call_count,2)

    @patch('research.live_xhs.adapter')
    def test_login(self,adapter):
        api=adapter.return_value
        api.check_login_status.return_value={'logged_in':False}
        with patch('research.sources.xhs') as cache:
            rows,log=collect('样例主题',['xiaohongshu'],online=True)
            self.assertEqual(log['xiaohongshu']['reason'],'login_required')
            api.search_feeds.assert_not_called()
            cache.assert_not_called()
