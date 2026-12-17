import unittest
from unittest.mock import patch
from pathlib import Path
from tempfile import TemporaryDirectory
from research.sources import CATALOG,collect,safe_url
from research.cli import audit,new_report_folder,review,render


def entry(text,source='github',key='1'):
    return dict(source=source,id=key,url='https://example.org/'+key,title='测试',text=text,type='正文')


class Tests(unittest.TestCase):
    def test_default_report_directories_are_unique_and_local(self):
        with TemporaryDirectory() as folder:
            root = Path(folder)
            with patch('research.cli.ROOT', root):
                first = new_report_folder('示例/对象')
                second = new_report_folder('示例/对象')
            self.assertEqual(first.parent, root / 'reports')
            self.assertEqual(second.parent, first.parent)
            self.assertTrue(first.is_dir() and second.is_dir())
            self.assertNotEqual(first, second)
            self.assertIn('示例-对象', first.name)

    def test_selection(self):
        self.assertEqual(len(CATALOG),33)
        with patch('research.sources.get') as get,patch('research.sources.xhs') as cache:
            for selected in [[],['github','x'],['xiaohongshu','twitter'],['X'],['douban']]:
                with self.assertRaises(ValueError):
                    collect('test',selected,online=True)
            with self.assertRaises(ValueError):
                collect('test',['github'])
            get.assert_not_called()
            cache.assert_not_called()

    def test_links(self):
        for host in ['X.COM','mobile.twitter.com','t.co','www.x.com.','xquik.com','trends24.in']:
            self.assertFalse(safe_url('https://'+host+'/note'))
        self.assertTrue(safe_url('https://www.v2ex.com/t/1'))

    def test_irrelevant(self):
        with patch('research.sources.get',return_value={'hits':[dict(title='赏花攻略',objectID='1'),
                dict(title='半导体',objectID='2',url='https://x.com/abc')]}) as get:
            rows,log=collect('半导体',['hackernews'],online=True)
            self.assertEqual(rows,[])
            self.assertEqual(log['hackernews']['rejected'],2)
            get.assert_called_once()
            self.assertTrue(get.call_args.args[0].startswith('https://hn.algolia.com/'))

    def test_rss(self):
        with TemporaryDirectory() as d:
            p=Path(d)/'sample.xml'
            p.write_text('<rss><channel><item><title>研究</title><link>https://example.org/1</link></item></channel></rss>',encoding='utf8')
            self.assertEqual(len(collect('研究',['rss'],rss=p)[0]),1)

    def test_polarity_and_repost(self):
        a='示例项目组在特定阶段需要在周末处理工作'
        b=a.replace('需要','不需要')
        groups=audit([entry(a),entry(b,key='2'),entry(a,'rss','3')],['github','rss'])
        self.assertEqual(len(groups),2)
        self.assertEqual(len(groups[0]['origins']),2)
        self.assertEqual(groups[0]['similar'],['E002'])
        self.assertEqual(len(audit([entry('方案甲'),entry('方案乙',key='2')],['github'])),2)

    def test_review(self):
        groups=audit([entry('这项体验是否便利？')],['github'])
        self.assertEqual(groups[0]['kind'],'提问')
        with self.assertRaises(ValueError):
            review(groups,[dict(source='github',id='1',quote='可以确认体验良好')])

    def test_html(self):
        with TemporaryDirectory() as d:
            groups=audit([entry('<script>alert(1)</script>')],['github'])
            render(dict(topic='测试',time='',coverage={},evidence=groups,claims=[]),Path(d))
            html=(Path(d)/'report.html').read_text(encoding='utf8')
            self.assertNotIn('<script>alert(1)',html)
            self.assertNotIn('@@',html)
            self.assertIn('target="_blank" rel="noopener noreferrer"',html)


if __name__=='__main__':
    unittest.main()
