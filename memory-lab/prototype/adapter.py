import os
from secrets import compare_digest
from uuid import uuid4

from .http_api import Rejected, call, serve
from .write_request import WriteRequest


def create_app(tokens, guard_url, guard_token):
    if not all(tokens.values()) or len(set(tokens.values())) != len(tokens):
        raise ValueError("Guest tokens must be nonempty and distinct")

    def app(method, path, headers, payload):
        if (method, path) != ("POST", "/write"):
            raise Rejected(404, "not_found")
        supplied = headers.get("Authorization", "").encode()
        vm_id = next(
            (vm for vm, key in tokens.items() if compare_digest(supplied, f"Bearer {key}".encode())),
            None,
        )
        if vm_id is None:
            raise Rejected(401, "invalid_token")

        WriteRequest.parse(payload)
        request_id = str(uuid4())
        trusted = {
            "request_id": request_id,
            "vm_id": vm_id,
            "write": payload,
        }
        try:
            return call(guard_url, "/evaluate", guard_token, trusted)
        except (OSError, ValueError):
            return 503, {"request_id": request_id, "reason": "outcome_unknown"}

    return app


if __name__ == "__main__":
    serve(create_app(
        {"vm1": os.environ["VM1_TOKEN"], "vm2": os.environ["VM2_TOKEN"]},
        os.environ["GUARD_URL"], os.environ["ADAPTER_TOKEN"],
    ), 8701)
