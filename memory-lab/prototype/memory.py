import os
from dataclasses import dataclass
from threading import Lock

from .http_api import Rejected, fields, require_token, serve
from .write_request import WriteRequest, violation


@dataclass
class Region:
    data: bytearray
    writer: str | None
    version: int = 1

    def rules(self):
        return {"size": len(self.data), "writer": self.writer, "version": self.version}


class Memory:
    def __init__(self):
        self._regions = {
            "vm1.exchange": Region(bytearray(64), "vm1"),
            "vm1.device": Region(bytearray(16), None),
            "vm2.config": Region(bytearray(32), "vm2"),
        }
        self._lock = Lock()

    def _region(self, name):
        region = self._regions.get(name)
        if region is None:
            raise Rejected(404, "unknown_region")
        return region

    def rules(self, name):
        with self._lock:
            return self._region(name).rules()

    def write(self, request, vm_id, expected_version):
        with self._lock:
            region = self._region(request.region)
            if (
                type(expected_version) is not int
                or region.version != expected_version
            ):
                raise Rejected(409, "rules_changed")
            reason = violation(request, vm_id, region.rules())
            if reason:
                raise Rejected(403, reason)
            end = request.offset + len(request.data)
            region.data[request.offset:end] = request.data
            return len(request.data)


def create_app(store, guard_token):
    def app(method, path, headers, payload):
        require_token(headers, guard_token)
        if (method, path) == ("POST", "/rules"):
            fields(payload, "region")
            if type(payload["region"]) is not str:
                raise Rejected(400, "invalid_region")
            return 200, store.rules(payload["region"])
        if (method, path) == ("POST", "/commit"):
            fields(payload, "write", "vm_id", "version")
            request = WriteRequest.parse(payload["write"])
            written = store.write(request, payload["vm_id"], payload["version"])
            return 200, {"bytes_written": written}
        raise Rejected(404, "not_found")

    return app


if __name__ == "__main__":
    serve(create_app(Memory(), os.environ["MEMORY_TOKEN"]), 8703)
