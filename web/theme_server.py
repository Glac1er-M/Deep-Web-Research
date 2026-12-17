"""Loopback-only theme preference service and local report viewer."""

import argparse
import hmac
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
import secrets
from threading import Lock
from urllib.parse import unquote, urlsplit


WEB = Path(__file__).resolve().parent
ROOT = WEB.parent
HOST = '127.0.0.1'
PORT = 38479
URL = f'http://{HOST}:{PORT}'
CONFIG = ROOT / 'theme-config.js'
THEMES = {'light', 'dark'}


def initialize():
    if not CONFIG.exists():
        config = {'url': f'{URL}/theme', 'key': secrets.token_urlsafe(32)}
        with CONFIG.open('x', encoding='utf-8') as file:
            file.write('window.deepWebResearchThemeConfig = ' + json.dumps(config) + ';\n')
    return json.loads(CONFIG.read_text(encoding='utf-8').split('=', 1)[1].strip().rstrip(';'))


class Preferences:
    def __init__(self, path):
        self.path = path
        self.lock = Lock()

    def read(self):
        with self.lock:
            if not self.path.is_file():
                return 'dark'
            theme = self.path.read_text(encoding='utf-8').strip()
            return theme if theme in THEMES else 'dark'

    def write(self, theme):
        with self.lock:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            temporary = self.path.with_suffix('.tmp')
            temporary.write_text(theme + '\n', encoding='utf-8')
            temporary.replace(self.path)


class Handler(BaseHTTPRequestHandler):
    def address_allowed(self):
        return self.headers.get('Host') == f'{HOST}:{PORT}'

    def send(self, status, body=b'', mime='application/json', allow_origin=False):
        self.send_response(status)
        self.send_header('Content-Type', mime)
        self.send_header('Content-Length', str(len(body)))
        self.send_header('Cache-Control', 'no-store')
        self.send_header('X-Content-Type-Options', 'nosniff')
        self.send_header('Referrer-Policy', 'no-referrer')
        if allow_origin:
            self.send_header('Access-Control-Allow-Origin', '*')
            self.send_header('Access-Control-Allow-Methods', 'GET, PUT, OPTIONS')
            self.send_header('Access-Control-Allow-Headers', 'Content-Type, X-DWR-Theme-Key')
            self.send_header('Access-Control-Allow-Private-Network', 'true')
        else:
            self.send_header('Cross-Origin-Resource-Policy', 'same-origin')
        self.end_headers()
        self.wfile.write(body)

    def authorized(self):
        candidate = self.headers.get('X-DWR-Theme-Key', '').encode()
        return self.address_allowed() and hmac.compare_digest(candidate, self.server.theme_key)

    def theme_response(self, theme):
        self.send(200, json.dumps({'theme': theme}).encode(), allow_origin=True)

    def do_OPTIONS(self):
        if self.address_allowed() and self.path == '/theme':
            self.send(204, allow_origin=True)
        else:
            self.send(404)

    def do_PUT(self):
        if self.path != '/theme' or not self.authorized():
            self.send(403, allow_origin=True)
            return
        try:
            size = int(self.headers.get('Content-Length', '0'))
            if not 1 <= size <= 80:
                raise ValueError
            theme = json.loads(self.rfile.read(size))['theme']
            if theme not in THEMES:
                raise ValueError
        except (ValueError, TypeError, KeyError):
            self.send(400, allow_origin=True)
            return
        self.server.preferences.write(theme)
        self.theme_response(theme)

    def do_GET(self):
        path = unquote(urlsplit(self.path).path)
        if not self.address_allowed():
            self.send(403)
            return
        if path == '/theme':
            if not self.authorized():
                self.send(403, allow_origin=True)
                return
            self.theme_response(self.server.preferences.read())
            return
        if path == '/theme-config.js':
            if self.headers.get('Sec-Fetch-Site') not in {'same-origin', 'none'}:
                self.send(403)
                return
            file = CONFIG
        elif path in {'/', '/prompt-builder.html', '/theme.css', '/theme.js'}:
            file = WEB / (path[1:] or 'prompt-builder.html')
        elif path.startswith('/reports/') and path.endswith('/report.html'):
            file = (ROOT / path.lstrip('/')).resolve()
            if not file.is_relative_to(ROOT / 'reports'):
                self.send(404)
                return
        else:
            self.send(404)
            return
        if not file.is_file():
            self.send(404)
            return
        content_types = {'.html': 'text/html', '.css': 'text/css', '.js': 'text/javascript'}
        self.send(200, file.read_bytes(), content_types[file.suffix] + '; charset=utf-8')

    def log_message(self, *_):
        pass


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--init', action='store_true', help='Prepare local configuration and exit.')
    args = parser.parse_args()
    config = initialize()
    if args.init:
        return
    with ThreadingHTTPServer((HOST, PORT), Handler) as server:
        server.theme_key = config['key'].encode()
        server.preferences = Preferences(Path.home() / 'AppData/Local/Deep-Web-Research/theme')
        server.serve_forever()


if __name__ == '__main__':
    main()
