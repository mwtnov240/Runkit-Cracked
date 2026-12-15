"""HTTPS trust for everything in this process: the loader and RUNKIT running inside it.

Python on Windows trusts only the root certificates Windows has already downloaded, and Windows fetches roots lazily
(Chrome and Edge keep their own lists, so a working browser proves nothing). A PC that never fetched the root behind
the server's certificate (ISRG Root X1 for Let's Encrypt) fails every HTTPS call with 'unable to get local issuer
certificate', which the loader used to show as "Can't reach the server". So trust is Windows' store (which keeps
antivirus and company roots working) plus the Mozilla list bundled with the loader (certifi)."""

import ssl
import threading

_ctx = None
_lock = threading.Lock()


def context():
    global _ctx
    with _lock:
        if _ctx is None:
            ctx = ssl.create_default_context()
            try:
                import certifi
                ctx.load_verify_locations(certifi.where())
            except Exception:
                pass
            _ctx = ctx
    return _ctx


def install():
    """Every urllib / http.client HTTPS call in the process uses context() unless it passes a context of its own."""
    ssl._create_default_https_context = context


def bundled():
    """The Mozilla list is there (the exe's self-test checks this)."""
    try:
        import os
        import certifi
        return os.path.isfile(certifi.where())
    except Exception:
        return False


def why(e):
    """A short reason for a failed connection: 'certificate', 'timeout', 'blocked', 'dns' or 'network'."""
    import socket
    r = getattr(e, 'reason', e)
    text = f'{type(r).__name__} {r}'.lower()
    if isinstance(r, ssl.SSLCertVerificationError) or 'certificate' in text:
        return 'certificate'
    if isinstance(r, (TimeoutError, socket.timeout)) or 'timed out' in text:
        return 'timeout'
    if isinstance(r, socket.gaierror) or 'getaddrinfo' in text:
        return 'dns'
    if isinstance(r, (ConnectionRefusedError, ConnectionResetError, ConnectionAbortedError)) or 'forcibly' in text:
        return 'blocked'
    return 'network'
