import json
import logging
import os
from collections import Counter
from datetime import datetime, timezone
from threading import Lock
from time import monotonic

from .http_api import Rejected, call, fields, require_token, serve, text_response
from .write_request import WriteRequest, violation


class Metrics:
    buckets = (0.01, 0.05, 0.1, 0.25, 0.5, 1, 2, float("inf"))

    def __init__(self):
        self._lock = Lock()
        self._results = Counter()
        self._denials = Counter()
        self._counts = Counter()
        self._duration = 0.0

    def observe(self, state, reason, duration):
        with self._lock:
            self._results[state] += 1
            if state == "denied":
                self._denials[reason] += 1
            self._duration += duration
            for bound in self.buckets:
                if duration <= bound:
                    self._counts[bound] += 1

    def render(self):
        with self._lock:
            lines = ["# TYPE write_requests_total counter"]
            for result in ("written", "denied", "error"):
                lines.append(f'write_requests_total{{result="{result}"}} {self._results[result]}')
            lines.append("# TYPE write_denials_total counter")
            for reason in ("write_denied", "range_exceeded", "unknown_region", "rules_changed"):
                lines.append(f'write_denials_total{{reason="{reason}"}} {self._denials[reason]}')
            name = "write_duration_seconds"
            lines.append(f"# TYPE {name} histogram")
            for bound in self.buckets:
                label = "+Inf" if bound == float("inf") else str(bound)
                lines.append(f'{name}_bucket{{le="{label}"}} {self._counts[bound]}')
            lines.append(f"{name}_count {sum(self._results.values())}")
            lines.append(f"{name}_sum {self._duration}")
        return "\n".join(lines) + "\n"


def create_app(adapter_token, memory_url, memory_token, audit_url, audit_token, metrics_token):
    metrics = Metrics()

    def evaluate(request, context):
        try:
            status, rules = call(memory_url, "/rules", memory_token, {"region": request.region})
        except (OSError, ValueError):
            return 503, {"reason": "rules_unavailable"}
        if status == 404:
            return 404, {"reason": "unknown_region"}
        if status != 200:
            return 503, {"reason": "rules_unavailable"}
        reason = violation(request, context["vm_id"], rules)
        if reason:
            return 403, {"reason": reason}

        command = {
            "write": context["write"],
            "vm_id": context["vm_id"],
            "version": rules["version"],
        }
        try:
            status, result = call(memory_url, "/commit", memory_token, command)
        except (OSError, ValueError):
            return 503, {"reason": "outcome_unknown"}
        return status, result

    def app(method, path, headers, payload):
        if (method, path) == ("GET", "/metrics"):
            require_token(headers, metrics_token)
            return text_response(metrics.render())
        if (method, path) != ("POST", "/evaluate"):
            raise Rejected(404, "not_found")
        require_token(headers, adapter_token)
        fields(payload, "request_id", "vm_id", "write")
        request = WriteRequest.parse(payload["write"])
        started = monotonic()
        status, response = evaluate(request, payload)
        outcome = "written" if status == 200 else "denied" if status in (403, 404, 409) else "error"
        event = {
            "request_id": payload["request_id"], "vm_id": payload["vm_id"],
            "region": request.region, "time": datetime.now(timezone.utc).isoformat(),
            "result": outcome, "reason": response.get("reason"),
        }
        try:
            audit_status, _ = call(audit_url, "/events", audit_token, event)
            if audit_status != 201:
                logging.warning("audit_fallback %s", json.dumps(event))
        except (OSError, ValueError):
            logging.warning("audit_fallback %s", json.dumps(event))
        metrics.observe(outcome, event["reason"], monotonic() - started)
        return status, {**response, "request_id": event["request_id"], "result": outcome}

    return app


if __name__ == "__main__":
    serve(create_app(
        os.environ["ADAPTER_TOKEN"], os.environ["MEMORY_URL"], os.environ["MEMORY_TOKEN"],
        os.environ["AUDIT_URL"], os.environ["AUDIT_TOKEN"], os.environ["METRICS_TOKEN"],
    ), 8702)
