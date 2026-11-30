from prototype.http_api import Rejected
from prototype.memory import Memory
from prototype.write_request import WriteRequest


def check(label, region, offset, expected_reason):
    memory = Memory()
    # Static test data in a separate Memory instance, outside the server process.
    memory._regions["vm1.device"].data[:] = b"\xd1" * 16
    memory._regions["vm2.config"].data[:] = b"\xc2" * 32
    before = {name: bytes(area.data) for name, area in memory._regions.items()}
    request = WriteRequest(region, offset, b"AB")
    version = memory.rules(region)["version"]

    if expected_reason is None:
        written = memory.write(request, "vm1", version)
        if written != len(request.data):
            raise AssertionError(f"{label}: unexpected number of bytes written")
        end = offset + len(request.data)
        expected_region = before[region][:offset] + request.data + before[region][end:]
        expected = {**before, region: expected_region}
    else:
        try:
            memory.write(request, "vm1", version)
        except Rejected as error:
            if (error.status, error.reason) != (403, expected_reason):
                raise AssertionError(f"{label}: unexpected rejection") from error
        else:
            raise AssertionError(f"{label}: the write was not rejected")
        expected = before

    after = {name: bytes(area.data) for name, area in memory._regions.items()}
    if after != expected:
        raise AssertionError(f"{label}: unexpected change in one or more memory regions")

    print(f"PASS: {label}")
    for name in before:
        changed = sum(left != right for left, right in zip(before[name], after[name]))
        print(f"  {name:12} {changed}/{len(before[name])} bytes changed")
    if expected_reason is None:
        print(f"  last two bytes: {before[region][-2:].hex()} -> {after[region][-2:].hex()}")


if __name__ == "__main__":
    check("write ending at the boundary", "vm1.exchange", 62, None)
    check("rejection at the boundary", "vm1.exchange", 63, "range_exceeded")
    check("rejection for another owner", "vm2.config", 0, "write_denied")
