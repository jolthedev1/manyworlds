"""Reference signing relay for the Storyblocks API. Deploy on infrastructure the owner controls
(VM, container or serverless), NOT in a studio session: it is where the private key lives.

    STORYBLOCKS_PUBLIC_KEY / STORYBLOCKS_PRIVATE_KEY: from the host's secret store
    RELAY_TOKEN: bearer the studio's proxy injects (saved as a network secret for the relay host)

Accepts GET /api/v2/... with `Authorization: Bearer <RELAY_TOKEN>`, adds APIKEY/EXPIRES/HMAC and
forwards to https://api.storyblocks.com. Only /api/v2/ GET paths are forwarded. Standard library only.
Run: python tools/storyblocks_relay.py  (listens on :8787; put TLS in front of it).
"""

import hmac
import os
import sys
import time
import urllib.parse
import urllib.request
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from studio.sourcing.sources.storyblocks import hmac_sign  # noqa: E402

UPSTREAM = "https://api.storyblocks.com"


class Relay(BaseHTTPRequestHandler):
    def do_GET(self):
        token = os.environ["RELAY_TOKEN"]
        if not hmac.compare_digest(self.headers.get("Authorization", ""), f"Bearer {token}"):
            return self.send_error(401)
        u = urllib.parse.urlsplit(self.path)
        if not u.path.startswith("/api/v2/"):
            return self.send_error(404)
        expires = int(time.time()) + 3600
        q = urllib.parse.parse_qsl(u.query) + [("APIKEY", os.environ["STORYBLOCKS_PUBLIC_KEY"]), ("EXPIRES", str(expires)),
                                              ("HMAC", hmac_sign(os.environ["STORYBLOCKS_PRIVATE_KEY"], expires, u.path))]
        try:
            with urllib.request.urlopen(f"{UPSTREAM}{u.path}?{urllib.parse.urlencode(q)}", timeout=30) as r:
                body, status = r.read(), r.status
        except urllib.error.HTTPError as e:
            body, status = e.read(), e.code
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)


if __name__ == "__main__":
    HTTPServer(("0.0.0.0", int(os.environ.get("PORT", "8787"))), Relay).serve_forever()
