"""Run a site-limited search in a dedicated, visible Playwright Chromium."""
import argparse
from contextlib import contextmanager
import json
import os
from pathlib import Path
import sys
from tempfile import gettempdir

from . import google
from .community import DOMAINS, SEARCH_FAILURES, load_index


INSTALL = ('python -m pip install -r requirements-browser.txt',
           'python -m playwright install chromium')
TIMEOUT = 15_000
DEFAULT_VERIFICATION_WAIT = 120


class ProfileBusy(Exception):
    pass


def profile_path():
    home = Path.home()
    if sys.platform == 'win32':
        base = Path(os.getenv('LOCALAPPDATA') or home / 'AppData/Local')
        app = 'Deep-Web-Research'
    elif sys.platform == 'darwin':
        base, app = home / 'Library/Application Support', 'Deep-Web-Research'
    else:
        base = Path(os.getenv('XDG_DATA_HOME') or home / '.local/share')
        app = 'deep-web-research'
    profile = (base / app / 'browser-profile').resolve()
    if any(profile.is_relative_to(root) for root in (
        Path(__file__).resolve().parents[1], Path(gettempdir()).resolve(),
    )):
        raise PermissionError('Browser profile must be outside the repository and temporary files')
    return profile


@contextmanager
def profile_lock(profile):
    profile.mkdir(parents=True, exist_ok=True)
    with (profile / '.dwr.lock').open('a+b') as guard:
        try:
            if sys.platform == 'win32':
                import msvcrt
                msvcrt.locking(guard.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl
                fcntl.flock(guard, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError as exc:
            raise ProfileBusy from exc
        except OSError as exc:
            if sys.platform == 'win32' and exc.errno == 13:
                raise ProfileBusy from exc
            raise
        yield  # The OS releases the lock when the file closes, including on interruption.


def notify_verification(source, seconds):
    notice = dict(event='action_required', backend='playwright', source=source,
                  status='verification_required', wait_seconds=seconds,
                  message=f'请在独立 Chromium 窗口内手动完成 Google 人机验证。等待 {seconds} 秒。')
    print(json.dumps(notice, ensure_ascii=False), file=sys.stderr, flush=True)
    if sys.platform == 'win32':
        import winsound
        try:
            winsound.MessageBeep(winsound.MB_ICONEXCLAMATION)
        except RuntimeError:
            pass  # The terminal notification stays available when sound fails.


def search(source, query, limit, verification_wait=DEFAULT_VERIFICATION_WAIT):
    try:
        from playwright.sync_api import Error, TimeoutError, sync_playwright
    except ImportError:
        return 'dependency_missing', []
    try:
        profile = profile_path()
        with profile_lock(profile), sync_playwright() as playwright:
            if not Path(playwright.chromium.executable_path).is_file():
                return 'browser_missing', []
            try:
                context = playwright.chromium.launch_persistent_context(
                    str(profile), headless=False, accept_downloads=False, timeout=TIMEOUT,
                )
            except Error:
                return 'launch_failed', []
            try:
                page = context.pages[0] if context.pages else context.new_page()
                page.set_default_timeout(TIMEOUT)
                for _ in range(2):
                    try:
                        response = page.goto(google.search_url(query), wait_until='domcontentloaded',
                                             timeout=TIMEOUT)
                    except TimeoutError:
                        status = 'timeout'
                    except Error as error:
                        if 'net::ERR_' not in str(error):
                            return 'provider_error', []
                        status = 'network_error'
                    else:
                        if response is None:
                            return 'network_error', []
                        result = google.extract(page, response.status, source, limit)
                        if result[0] != 'verification_required' or not verification_wait:
                            return result
                        notify_verification(source, verification_wait)
                        try:
                            page.bring_to_front()
                            google.wait_for_results(page, query, verification_wait * 1000)
                            return google.extract(page, None, source, limit)
                        except TimeoutError:
                            return result
                        except Error:
                            if page.is_closed():
                                return result
                            raise
                return status, []
            finally:
                context.close()
    except ProfileBusy:
        return 'profile_busy', []
    except PermissionError:
        return 'permission_denied', []
    except TimeoutError:
        return 'timeout', []
    except (OSError, Error):
        return 'provider_error', []


def prior_attempts(path, source, topic, cross_check):
    if path is None:
        if cross_check:
            raise ValueError('--cross-check requires --prior-index with a zero-result Agent search')
        return []
    _, attempts = load_index(path, topic, [source], include_attempts=True)
    history = attempts.get(source, [])
    if len(history) != 1 or history[0]['backend'] != 'agent':
        raise ValueError('--prior-index requires one Agent search attempt')
    status = history[0]['status']
    if not (status == 'empty' if cross_check else status in SEARCH_FAILURES):
        raise ValueError('Agent results are ready to import; zero results require explicit --cross-check')
    return history


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--source', required=True, choices=DOMAINS)
    parser.add_argument('--query', required=True, help='Topic without a site: prefix')
    parser.add_argument('--limit', type=int, default=10, choices=range(1, 21), metavar='1–20')
    parser.add_argument('--out', type=Path, required=True, help='New index JSON file')
    parser.add_argument('--prior-index', type=Path, help='Index recording the prior Agent attempt')
    parser.add_argument('--cross-check', action='store_true', help='Explicitly recheck a valid empty Agent result')
    parser.add_argument('--verification-wait', type=int, default=DEFAULT_VERIFICATION_WAIT,
                        help='Seconds to wait for manual Google verification (0–600, default 120)')
    args = parser.parse_args(argv)
    if not 1 <= len(args.query.strip()) <= 240 or 'site:' in args.query.casefold():
        parser.error('--query must contain 1–240 characters without a site: operator')
    if not 0 <= args.verification_wait <= 600:
        parser.error('--verification-wait must be between 0 and 600 seconds')
    if args.out.exists():
        parser.error('--out must be a new file')
    try:
        history = prior_attempts(args.prior_index, args.source, args.query, args.cross_check)
        args.out.parent.mkdir(parents=True, exist_ok=True)
    except (OSError, ValueError) as exc:
        parser.error(str(exc))
    query = f'site:{DOMAINS[args.source]} {args.query}'
    try:
        status, rows = search(args.source, query, args.limit, args.verification_wait)
    except KeyboardInterrupt:
        status, rows = 'interrupted', []
    history.append(dict(backend='playwright', query=query, status=status))
    doc = dict(topic=args.query, results={args.source: rows}, search={args.source: history})
    try:
        with args.out.open('x', encoding='utf8') as file:
            json.dump(doc, file, ensure_ascii=False, indent=2)
            file.write('\n')
    except OSError as exc:
        parser.error(str(exc))
    result = dict(backend='playwright', source=args.source, status=status, count=len(rows), path=str(args.out))
    if status == 'dependency_missing':
        result['hint'] = INSTALL
    elif status == 'browser_missing':
        result['hint'] = INSTALL[1:]
    print(json.dumps(result, ensure_ascii=True))
    return 130 if status == 'interrupted' else int(status not in {'ok', 'empty'})


if __name__ == '__main__':
    sys.exit(main())
