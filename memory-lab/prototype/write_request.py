import base64
import re
from dataclasses import dataclass

from .http_api import Rejected, fields


@dataclass(frozen=True)
class WriteRequest:
    region: str
    offset: int
    data: bytes

    @classmethod
    def parse(cls, payload):
        fields(payload, "region", "offset", "data_b64")
        region, offset, encoded = (payload[key] for key in ("region", "offset", "data_b64"))
        if type(region) is not str or not re.fullmatch(r"[a-z0-9.]{1,40}", region):
            raise Rejected(400, "invalid_region")
        if type(offset) is not int or offset < 0 or type(encoded) is not str:
            raise Rejected(400, "invalid_write")
        try:
            data = base64.b64decode(encoded, validate=True)
        except ValueError as error:
            raise Rejected(400, "invalid_data") from error
        if not data:
            raise Rejected(400, "empty_write")
        return cls(region, offset, data)


def violation(request, vm_id, rules):
    if rules["writer"] != vm_id:
        return "write_denied"
    end = request.offset + len(request.data)
    if end > rules["size"]:
        return "range_exceeded"
    return None
