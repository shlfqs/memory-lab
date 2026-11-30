import json
import os
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from secrets import compare_digest
from urllib.error import HTTPError
from urllib.request import Request, urlopen


class Rejected(Exception):
    def __init__(self, status, reason):
        self.status = status
        self.reason = reason


def require_token(headers, token):
    actual = headers.get("Authorization", "").encode()
    expected = f"Bearer {token}".encode()
    if not token or not compare_digest(actual, expected):
        raise Rejected(401, "invalid_token")


def fields(value, *names):
    if type(value) is not dict or value.keys() != set(names):
        raise Rejected(400, "invalid_fields")


def text_response(body):
    return 200, body.encode("utf-8"), "text/plain; version=0.0.4; charset=utf-8"


def call(url, path, token, payload):
    request = Request(
        url + path,
        data=json.dumps(payload).encode("utf-8"),
        headers={"Authorization": f"Bearer {token}", "Content-Type": "application/json"},
    )
    try:
        with urlopen(request, timeout=2) as response:
            return response.status, json.load(response)
    except HTTPError as response:
        with response:
            return response.code, json.load(response)


def make_server(app, host="127.0.0.1", port=0):
    class Handler(BaseHTTPRequestHandler):
        def setup(self):
            self.request.settimeout(5)
            super().setup()

        def do_GET(self):
            self.dispatch()

        def do_POST(self):
            self.dispatch()

        def dispatch(self):
            try:
                if self.command == "GET" and self.path == "/health":
                    result = 200, {"status": "ok"}
                else:
                    payload = self.read_json() if self.command == "POST" else None
                    result = app(self.command, self.path, self.headers, payload)
            except Rejected as error:
                result = error.status, {"reason": error.reason}
            if len(result) == 3:
                status, body, content_type = result
            else:
                status, value = result
                body = json.dumps(value).encode("utf-8")
                content_type = "application/json"
            self.send_response(status)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def read_json(self):
            if self.headers.get_content_type() != "application/json":
                raise Rejected(415, "expected_json")
            try:
                length = int(self.headers.get("Content-Length", "0"))
                if not 0 < length <= 32768:
                    raise Rejected(400, "invalid_length")
                return json.loads(self.rfile.read(length))
            except (ValueError, RecursionError) as error:
                raise Rejected(400, "invalid_json") from error

        def log_message(self, format, *args):
            return

    return ThreadingHTTPServer((host, port), Handler)


def serve(app, default_port):
    host = os.environ.get("LISTEN_HOST", "127.0.0.1")
    port = int(os.environ.get("LISTEN_PORT", default_port))
    with make_server(app, host, port) as server:
        server.serve_forever()
