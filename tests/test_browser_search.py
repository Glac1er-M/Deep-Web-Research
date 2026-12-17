from contextlib import nullcontext, redirect_stderr, redirect_stdout
from io import StringIO
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
from types import ModuleType
from unittest import TestCase
from unittest.mock import Mock, patch
from urllib.parse import urlencode

from research import browser_search, google
from research.cli import audit, render
from research.community import load_index
from research.rounds import merge
from research.sources import collect


TOPIC = 'Python'
LINK = 'https://www.zhihu.com/question/123'


class BrowserSearchTests(TestCase):
    def setUp(self):
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        self.index = self.root / 'agent.json'

    def agent_index(self, status, rows=()):
        self.index.write_text(json.dumps(dict(
            topic=TOPIC, results={'zhihu': list(rows)},
            search={'zhihu': [dict(backend='agent', query='site:zhihu.com Python', status=status)]},
        )), encoding='utf8')

    def test_agent_index_normalizes_and_preserves_evidence_boundary(self):
        row = dict(url=LINK + '?tracking=ignored', title='Python 问题', snippet='', date='2026-12-18')
        self.agent_index('ok', [row, dict(row, url=LINK), dict(row, url='https://zhihu.com.example/question/1')])
        with patch('research.sources.get') as network:
            records, coverage = collect(TOPIC, ['zhihu'], index_path=self.index)
        network.assert_not_called()
        self.assertEqual(len(records), 1)
        self.assertEqual(records[0]['url'], LINK)
        self.assertEqual(records[0]['date'], row['date'])
        self.assertEqual(records[0]['type'], '公开索引')
        self.assertEqual(records[0]['text'], '')
        self.assertEqual(coverage['zhihu']['backend'], 'agent')
        self.agent_index('ok', [dict(row, url='http://www.zhihu.com/question/1')])
        with self.assertRaisesRegex(ValueError, '有效索引'):
            load_index(self.index, TOPIC, ['zhihu'])

    def test_fallback_eligibility(self):
        self.agent_index('ok', [dict(url=LINK, title=TOPIC, snippet='')])
        with self.assertRaises(ValueError):
            browser_search.prior_attempts(self.index, 'zhihu', TOPIC, False)
        self.agent_index('empty')
        with self.assertRaises(ValueError):
            browser_search.prior_attempts(self.index, 'zhihu', TOPIC, False)
        self.assertEqual(browser_search.prior_attempts(self.index, 'zhihu', TOPIC, True)[0]['status'], 'empty')
        self.agent_index('network_error')
        self.assertEqual(browser_search.prior_attempts(self.index, 'zhihu', TOPIC, False)[0]['status'], 'network_error')

    def test_failed_fallback_round_preserves_attempts_and_budget(self):
        self.agent_index('network_error')
        out = self.root / 'browser.json'
        console = StringIO()
        with patch.object(browser_search, 'search', return_value=('verification_required', [])) as search, \
                redirect_stdout(console):
            code = browser_search.main(['--source', 'zhihu', '--query', TOPIC, '--out', str(out),
                                        '--prior-index', str(self.index)])
        self.assertEqual(code, 1)
        self.assertEqual(json.loads(console.getvalue())['status'], 'verification_required')
        search.assert_called_once_with('zhihu', 'site:zhihu.com Python', 10,
                                       browser_search.DEFAULT_VERIFICATION_WAIT)
        rows, coverage = collect(TOPIC, ['zhihu'], index_path=out)
        self.assertEqual(coverage['zhihu']['reason'], 'verification_required')
        batch = self.root / 'batch.json'
        batch.write_text(json.dumps(dict(topic=TOPIC, evidence=audit(rows, ['zhihu']), coverage=coverage)))
        plan = dict(topic=TOPIC, sources=['zhihu'], budget=2,
                    batches=[dict(source='zhihu', query=TOPIC, stage='discover', file=batch.name)])
        report = merge(plan, self.root)
        self.assertEqual(report['next']['remaining'], 0)
        self.assertEqual(report['next']['blocked'], ['zhihu'])
        render(report, self.root / 'merged')
        for filename in ('report.md', 'report.html', 'evidence.json'):
            text = (self.root / 'merged' / filename).read_text(encoding='utf8').replace(r'\_', '_')
            self.assertIn('network_error', text)
            self.assertIn('verification_required', text)
        with self.assertRaisesRegex(ValueError, '预算'):
            merge(dict(plan, budget=1), self.root)

    def test_google_states_and_scoped_results(self):
        selectors = {}
        page = Mock(url=google.ENDPOINT)
        page.locator.side_effect = lambda selector: selectors.setdefault(
            selector, Mock(**{'count.return_value': 0, 'evaluate_all.return_value': [],
                              'all_inner_texts.return_value': []}))
        self.assertEqual(google.extract(page, 200, 'zhihu', 10), ('parse_error', []))
        selectors[google.NO_RESULTS].all_inner_texts.return_value = ['Your search did not match any documents.']
        self.assertEqual(google.extract(page, 200, 'zhihu', 10), ('empty', []))
        self.assertEqual(google.extract(page, 401, 'zhihu', 10), ('login_required', []))
        self.assertEqual(google.extract(page, 403, 'zhihu', 10), ('permission_denied', []))
        page.url = 'https://www.google.com/sorry/index'
        self.assertEqual(google.extract(page, 429, 'zhihu', 10), ('verification_required', []))
        page.url = 'https://consent.google.com/m'
        self.assertEqual(google.extract(page, 200, 'zhihu', 10), ('permission_denied', []))
        page.url = google.ENDPOINT
        challenge = selectors[google.CHALLENGE]
        challenge.count.return_value = 1
        self.assertEqual(google.extract(page, 202, 'zhihu', 10), ('verification_required', []))
        challenge.count.return_value = 0
        entries = selectors[google.RESULT_LINKS]
        links = ['/url?' + urlencode({'q': LINK + '?tracking=1'}),
                 LINK, 'https://linux.do/t/example/123', 'http://www.zhihu.com/question/234',
                 'https://www.google.com/?q=example']
        entries.evaluate_all.return_value = [dict(url=link, title=TOPIC, snippet='摘要') for link in links]
        self.assertEqual(google.extract(page, 200, 'zhihu', 10),
                         ('ok', [dict(url=LINK, title=TOPIC, snippet='摘要')]))
        entries.evaluate_all.return_value = entries.evaluate_all.return_value[-1:]
        self.assertEqual(google.extract(page, 200, 'zhihu', 10), ('source_unavailable', []))

    def test_optional_dependency_and_browser_cleanup(self):
        with patch.dict(sys.modules, {'playwright.sync_api': None}):
            self.assertEqual(browser_search.search('zhihu', TOPIC, 10), ('dependency_missing', []))

        class DriverError(Exception):
            pass

        class DriverTimeout(DriverError):
            pass

        profile = self.root / 'profile'
        driver = Mock()
        driver.chromium.executable_path = str(self.root / 'chromium')
        launch = driver.chromium.launch_persistent_context
        api = ModuleType('playwright.sync_api')
        api.Error, api.TimeoutError = DriverError, DriverTimeout
        api.sync_playwright = lambda: nullcontext(driver)
        with patch.dict(sys.modules, {'playwright.sync_api': api}), \
                patch.object(browser_search, 'profile_path', return_value=profile):
            self.assertEqual(browser_search.search('zhihu', TOPIC, 10), ('browser_missing', []))
            (self.root / 'chromium').touch()
            launch.side_effect = DriverError
            self.assertEqual(browser_search.search('zhihu', TOPIC, 10), ('launch_failed', []))
            launch.side_effect = None
            context = launch.return_value
            context.pages = []
            page = context.new_page.return_value
            page.goto.side_effect = DriverTimeout
            self.assertEqual(browser_search.search('zhihu', TOPIC, 10), ('timeout', []))
            self.assertEqual(page.goto.call_count, 2)
            page.goto.assert_called_with(google.search_url(TOPIC), wait_until='domcontentloaded',
                                         timeout=browser_search.TIMEOUT)
            context.close.assert_called_once()
            page.goto.side_effect = KeyboardInterrupt
            with self.assertRaises(KeyboardInterrupt):
                browser_search.search('zhihu', TOPIC, 10)
            self.assertEqual(context.close.call_count, 2)
            with browser_search.profile_lock(profile):
                self.assertEqual(browser_search.search('zhihu', TOPIC, 10), ('profile_busy', []))

            page.goto.side_effect = None
            page.goto.return_value.status = 429
            blocked = ('verification_required', [])
            recovered = ('ok', [dict(url=LINK, title=TOPIC, snippet='')])
            notices = StringIO()

            def manual_wait(*args):
                notice = json.loads(notices.getvalue().splitlines()[-1])
                self.assertEqual((notice['event'], notice['wait_seconds']), ('action_required', 20))
                page.bring_to_front.assert_called_once()

            with redirect_stderr(notices), patch.object(browser_search.sys, 'platform', 'test'), \
                    patch.object(browser_search, 'profile_lock', return_value=nullcontext()), \
                    patch.object(google, 'extract', side_effect=[blocked, recovered]), \
                    patch.object(google, 'wait_for_results', side_effect=manual_wait) as wait:
                page.goto.reset_mock()
                self.assertEqual(browser_search.search('zhihu', TOPIC, 10, 20), recovered)
                wait.assert_called_once_with(page, TOPIC, 20_000)
                page.goto.assert_called_once()
            with redirect_stderr(StringIO()), patch.object(browser_search.sys, 'platform', 'test'), \
                    patch.object(browser_search, 'profile_lock', return_value=nullcontext()), \
                    patch.object(google, 'extract', return_value=blocked), \
                    patch.object(google, 'wait_for_results', side_effect=DriverTimeout) as wait:
                self.assertEqual(browser_search.search('zhihu', TOPIC, 10, 1), blocked)
                wait.assert_called_once()
                wait.reset_mock()
                self.assertEqual(browser_search.search('zhihu', TOPIC, 10, 0), blocked)
                wait.assert_not_called()
