"""Parse the public Google search result page."""
from urllib.parse import parse_qs, urlencode, urljoin, urlsplit

from .community import normalize_index_rows


ENDPOINT = 'https://www.google.com/search'
HOSTS = {'www.google.com', 'google.com'}
RESULT_LINKS = '#search a:has(h3), #rso a:has(h3)'
CHALLENGE = '#captcha-form, form[action*="/sorry/"], iframe[src*="recaptcha"]'
NO_RESULTS = '#topstuff [role="heading"], #topstuff p, #ofr'
NO_RESULTS_TEXT = (
    'did not match any documents', 'no results found for',
    '找不到和您查詢', '沒有找到符合', '找不到符合', '未找到和您查询', '找不到和您查询', '没有找到与',
)


def search_url(query):
    return ENDPOINT + '?' + urlencode({'q': query})


def result_target(href):
    try:
        target = urlsplit(urljoin(ENDPOINT, href))
        if target.scheme == 'https' and target.netloc in HOSTS and target.path == '/url':
            params = parse_qs(target.query)
            return (params.get('q') or params.get('url') or [None])[0]
        return href if href.startswith('https://') else None
    except ValueError:
        return None


def wait_for_results(page, query, timeout):
    page.wait_for_function(
        """({hosts, query, challenge, results, noResults, noResultsText}) => {
          const current = new URL(location.href);
          if (current.protocol !== 'https:' || !hosts.includes(current.host) ||
              current.pathname !== '/search' || current.searchParams.get('q')?.trim() !== query ||
              document.querySelector(challenge)) return false;
          return !!document.querySelector(results) ||
            Array.from(document.querySelectorAll(noResults)).some(element =>
              noResultsText.some(marker => element.innerText.toLowerCase().includes(marker)));
        }""",
        arg=dict(hosts=sorted(HOSTS), query=query.strip(), challenge=CHALLENGE,
                 results=RESULT_LINKS, noResults=NO_RESULTS, noResultsText=NO_RESULTS_TEXT),
        polling=500, timeout=timeout,
    )


def extract(page, http_status, source, limit):
    current = urlsplit(page.url)
    if http_status == 401 or current.hostname == 'accounts.google.com':
        return 'login_required', []
    if current.hostname in HOSTS and current.path.startswith('/sorry'):
        return 'verification_required', []
    if page.locator(CHALLENGE).count():
        return 'verification_required', []
    if http_status in {403, 429, 451} or current.hostname == 'consent.google.com':
        return 'permission_denied', []
    if http_status is not None and http_status >= 400:
        return 'provider_error', []
    if current.netloc not in HOSTS:
        return 'source_unavailable', []

    raw = page.locator(RESULT_LINKS).evaluate_all(
        """links => links.slice(0, 100).map(link => ({
          url: link.getAttribute('href') || '',
          title: (link.querySelector('h3')?.innerText || '').trim().slice(0, 500),
          snippet: ((link.closest('.MjjYud, .g, .Gx5Zad') || link.closest('[data-hveid]'))?.querySelector(
            '[data-sncf], .VwiC3b, .IsZvec, .BNeawe.s3v9rd')?.innerText || '')
            .trim().slice(0, 2000)
        }))"""
    )
    if not raw:
        text = ' '.join(page.locator(NO_RESULTS).all_inner_texts()).casefold()
        if any(marker in text for marker in NO_RESULTS_TEXT):
            return 'empty', []
        return 'parse_error', []
    if not any(row['url'] and row['title'] for row in raw):
        return 'parse_error', []
    results = normalize_index_rows(source, (dict(row, url=result_target(row['url'])) for row in raw), limit)
    return ('ok', results) if results else ('source_unavailable', [])
