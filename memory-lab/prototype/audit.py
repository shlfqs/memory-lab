import json
import os
from pathlib import Path
from threading import Lock

from .http_api import Rejected, fields, require_token, serve


def create_app(log_path, guard_token):
    log_path = Path(log_path)
    lock = Lock()

    def app(method, path, headers, payload):
        if (method, path) != ("POST", "/events"):
            raise Rejected(404, "not_found")
        require_token(headers, guard_token)
        fields(payload, "request_id", "vm_id", "region", "time", "result", "reason")
        try:
            with lock, log_path.open("a", encoding="utf-8") as handle:
                event = json.dumps(payload, ensure_ascii=False)
                handle.write(event + "\n")
        except OSError as error:
            raise Rejected(503, "audit_unavailable") from error
        return 201, {"stored": True}

    return app


if __name__ == "__main__":
    serve(create_app(os.environ["AUDIT_LOG"], os.environ["AUDIT_TOKEN"]), 8704)
