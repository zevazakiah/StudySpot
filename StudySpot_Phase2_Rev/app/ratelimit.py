"""Best-effort, in-process pilot abuse throttling. Not distributed protection.

Address and visitor identifiers are immediately hashed with a per-process key,
and counters are kept only in volatile memory. Frontend reverse proxy should
provide production rate limiting. No IP address is written to SQLite.
"""
from collections import defaultdict, deque
from hashlib import blake2b
from secrets import token_bytes
from threading import Lock
from time import monotonic

_KEY = token_bytes(32)
_lock = Lock()
_hits = defaultdict(deque)


def _hash(kind, raw):
    return blake2b(f"{kind}:{raw}".encode(), key=_KEY, digest_size=16).hexdigest()


def allow_feedback_request(client_host: str, visitor_id: str, now=None):
    """Accept at most 5 writes/min per browser ID and 90 writes/hour per peer.

    This is deliberately coarse: shared Wi-Fi/reverse proxies may share a peer.
    It does not defend against distributed or sophisticated automated abuse.
    """
    current = monotonic() if now is None else now
    with _lock:
        # Periodic cleanup prevents accumulation of stale identifiers.
        stale = [
            key for key, samples in _hits.items()
            if not samples or current - samples[-1] > 3600
        ]
        for key in stale:
            _hits.pop(key, None)

        peer_key = _hash("peer", client_host)
        browser_key = _hash("browser", visitor_id)
        checks = ((peer_key, 3600.0, 90), (browser_key, 60.0, 5))
        for key, window, limit in checks:
            samples = _hits[key]
            while samples and current - samples[0] >= window:
                samples.popleft()
            if len(samples) >= limit:
                return False
        for key, _, _ in checks:
            _hits[key].append(current)
        return True
