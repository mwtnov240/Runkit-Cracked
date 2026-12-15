"""Sign in with Discord, the loader's half. The server sends the browser back here after Discord (to 127.0.0.1 on a
port only this loader listens on) with a one-time hand-off; finish() turns it into a session and the browser tab
gets a short page saying how it went. Listens on 127.0.0.1 only, for one sign-in at a time."""

import html
import http.server
import threading
import urllib.parse

PATH = '/runkit-signin'
PAGES = {
    'signed_in': ("You're signed in", 'Go back to the RUNKIT Loader. You can close this tab.'),
    'device_limit': ('This account is on its PC limit',
                     'Go back to the RUNKIT Loader to see when a new PC can take over.'),
    'expired': ('This sign-in has expired',
                'Go back to the RUNKIT Loader and click Sign in with Discord again.'),
    'not_this': ("This sign-in isn't for this loader",
                 'Go back to the RUNKIT Loader and click Sign in with Discord again.'),
    'offline': ("Couldn't reach RUNKIT", 'Check your internet, then try again from the RUNKIT Loader.'),
}


def page(state):
    title, text = PAGES.get(state, PAGES['expired'])
    ok = state == 'signed_in'
    edge = 'linear-gradient(90deg,#FF1F4B,#1A63FF)' if ok else '#FF8A8D'
    return ('<!doctype html><html><head><meta charset="utf-8"><title>RUNKIT</title>'
            '<meta name="viewport" content="width=device-width,initial-scale=1"><style>'
            'body{margin:0;min-height:100vh;display:grid;place-items:center;background:#0A0D1A;'
            'color:#E4E5E8;font:16px/1.5 "Segoe UI",system-ui,sans-serif}'
            'main{position:relative;max-width:440px;padding:32px;background:#0E1222;border:1px solid #1C2238}'
            'main:before{content:"";position:absolute;left:0;right:0;top:0;height:3px;background:'
            + edge +
            '}h1{margin:0 0 8px;font-size:22px;font-style:italic}p{margin:0;color:#9095B0}</style></head>'
            '<body><main><h1>' + html.escape(title) + '</h1><p>' + html.escape(text) +
            '</p></main></body></html>')


class Listener:
    """finish(k) -> server answer dict (with 'state'); runs on the listener's thread."""

    def __init__(self, finish):
        self.finish = finish
        self.expect = None
        self.srv = None
        self.port = None
        self.lock = threading.Lock()

    def start(self):
        if self.srv:
            return self.port
        owner = self

        class Handler(http.server.BaseHTTPRequestHandler):
            def do_GET(self):
                u = urllib.parse.urlsplit(self.path)
                if u.path != PATH:
                    self.send_response(404)
                    self.end_headers()
                    return
                q = urllib.parse.parse_qs(u.query)
                state = (q.get('state') or [''])[0]
                k = (q.get('k') or [''])[0]
                with owner.lock:
                    want = owner.expect
                    if want and state == want and k:
                        owner.expect = None
                    else:
                        want = None
                if not want:
                    answer = 'not_this'
                else:
                    try:
                        answer = (owner.finish(k) or {}).get('state') or 'expired'
                    except Exception:
                        answer = 'offline'
                body = page(answer).encode()
                self.send_response(200 if answer == 'signed_in' else 400)
                self.send_header('Content-Type', 'text/html; charset=utf-8')
                self.send_header('Content-Length', str(len(body)))
                self.send_header('Cache-Control', 'no-store')
                self.send_header('Referrer-Policy', 'no-referrer')
                self.end_headers()
                self.wfile.write(body)

            def log_message(self, *a):
                pass

        self.srv = http.server.ThreadingHTTPServer(('127.0.0.1', 0), Handler)
        self.srv.daemon_threads = True
        self.port = self.srv.server_address[1]
        threading.Thread(target=self.srv.serve_forever, kwargs={'poll_interval': 0.3}, daemon=True).start()
        return self.port

    def wait_for(self, state):
        """The state this sign-in's hand-off has to carry (from the Discord link the server made)."""
        with self.lock:
            self.expect = state or None

    def stop(self):
        srv = self.srv
        self.srv = None
        self.port = None
        with self.lock:
            self.expect = None
        if srv:
            threading.Thread(target=lambda: (srv.shutdown(), srv.server_close()), daemon=True).start()
