"""Small web server: serves app/ and answers POST /api/chat.

    python -m kotoba.server            # http://127.0.0.1:8000
    python -m kotoba.server --host 0.0.0.0 --port 8080

Needs ANTHROPIC_API_KEY (environment or .env). The key stays on the server; the browser never sees it.
"""

from __future__ import annotations

import argparse
import json
import logging
import os
import threading
import time
from collections import defaultdict, deque
from functools import partial
import socketserver
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

from . import tutor

ROOT = Path(__file__).resolve().parent.parent
APP_DIR = ROOT / "app"
MAX_BODY = 64 * 1024
CSP = ("default-src 'self'; script-src 'self'; style-src 'self'; img-src 'self' data:; "
       "connect-src 'self'; base-uri 'none'; form-action 'none'; frame-ancestors 'none'")
log = logging.getLogger("kotoba")


class Limiter:
    """Per-visitor rate limit and a daily cap on API calls, so a public demo cannot run up the bill."""

    def __init__(self, per_minute: int = 15, per_day: int = 2000, clock=time.time):
        self.per_minute, self.per_day, self.clock = per_minute, per_day, clock
        self.recent: dict[str, deque] = defaultdict(deque)
        self.day, self.count = "", 0
        self.lock = threading.Lock()

    def allow(self, who: str) -> str | None:
        """None when allowed, else the reason: 'rate' or 'daily'."""
        now = self.clock()
        with self.lock:
            today = time.strftime("%Y-%m-%d", time.gmtime(now))
            if today != self.day:
                self.day, self.count = today, 0
            if self.count >= self.per_day:
                return "daily"
            q = self.recent[who]
            while q and now - q[0] > 60:
                q.popleft()
            if len(q) >= self.per_minute:
                return "rate"
            q.append(now)
            self.count += 1
            return None


class Handler(SimpleHTTPRequestHandler):
    client = None      # set by make_server
    limiter: Limiter

    def end_headers(self):
        self.send_header("Content-Security-Policy", CSP)
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "same-origin")
        self.send_header("Permissions-Policy", "microphone=(self), camera=(), geolocation=()")
        super().end_headers()

    def do_GET(self):
        url = urlsplit(self.path)
        if url.path != "/api/reminder.ics":
            return super().do_GET()
        from . import reminder  # daily reminder as a calendar event (no accounts, no push server)
        try:
            body = reminder.calendar(*reminder.check_params(parse_qs(url.query))).encode("utf-8")
        except tutor.BadRequest as err:
            return self.send_json(400, {"error": "bad_request", "detail": str(err)})
        self.send_response(200)
        self.send_header("Content-Type", "text/calendar; charset=utf-8")
        self.send_header("Content-Disposition", 'attachment; filename="kotoba-trip.ics"')
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, fmt, *args):  # no visitor IPs or message text in the logs
        log.debug(fmt, *args)

    def send_json(self, status: int, body: dict):
        data = json.dumps(body, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(data)

    def do_POST(self):
        if self.path != "/api/chat":
            return self.send_json(404, {"error": "not_found"})
        length = int(self.headers.get("Content-Length") or 0)
        if not 0 < length <= MAX_BODY:
            return self.send_json(413, {"error": "too_large"})
        try:
            data = json.loads(self.rfile.read(length))
            lang, scene, messages = tutor.check_request(data)
        except (json.JSONDecodeError, UnicodeDecodeError, tutor.BadRequest) as err:
            return self.send_json(400, {"error": "bad_request", "detail": str(err)})
        who = self.headers.get("X-Forwarded-For", self.client_address[0]).split(",")[0].strip()
        blocked = self.limiter.allow(who)
        if blocked:
            return self.send_json(429, {"error": blocked})
        try:
            return self.send_json(200, tutor.reply(self.client, lang, scene, messages))
        except tutor.TutorError as err:
            log.warning("no reply: %s", err)
            return self.send_json(502, {"error": "no_reply"})
        except Exception:  # API down, network, auth: the visitor gets a retry message, details stay in the log
            log.exception("chat failed")
            return self.send_json(502, {"error": "no_reply"})


def load_env(path: Path = ROOT / ".env") -> None:
    if not path.exists():
        return
    for line in path.read_text(encoding="utf-8").splitlines():
        key, sep, value = line.partition("=")
        if sep and key.strip() and not key.startswith("#"):
            os.environ.setdefault(key.strip(), value.strip().strip('"').strip("'"))


class Server(ThreadingHTTPServer):
    daemon_threads = True

    def server_bind(self):
        # HTTPServer.server_bind looks up the host name (socket.getfqdn), which can hang for many
        # seconds on some networks. The name is only used in logs, so skip the lookup.
        socketserver.TCPServer.server_bind(self)
        self.server_name, self.server_port = self.server_address[:2]


def make_server(host: str, port: int, client, limiter: Limiter | None = None) -> ThreadingHTTPServer:
    handler = type("BoundHandler", (Handler,), {"client": client, "limiter": limiter or Limiter()})
    return Server((host, port), partial(handler, directory=str(APP_DIR)))


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="Kotoba Trip web app")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=int(os.environ.get("PORT", 8000)))
    parser.add_argument("--demo", action="store_true", help="AIを使わず、決まった会話で画面を試す(APIキー不要)")
    args = parser.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    load_env()
    if args.demo:
        from .demo import DemoClient
        server = make_server(args.host, args.port, DemoClient())
        print(f"Kotoba Trip (demo, no AI): http://{args.host}:{args.port}/")
        server.serve_forever()
        return 0
    if not os.environ.get("ANTHROPIC_API_KEY"):
        print("ANTHROPIC_API_KEY がありません。.env か環境変数に入れてください(.env.example を参照)。")
        return 1
    import anthropic  # only the server needs the SDK; tests use a fake client

    limiter = Limiter(int(os.environ.get("KOTOBA_PER_MINUTE", 15)), int(os.environ.get("KOTOBA_PER_DAY", 2000)))
    server = make_server(args.host, args.port, anthropic.Anthropic(), limiter)
    print(f"Kotoba Trip: http://{args.host}:{args.port}/")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
