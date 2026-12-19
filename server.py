import json
import math
import os
from datetime import date, timedelta
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlsplit


ROOT = Path(__file__).resolve().parent


def _optional_metric(value, field, counts):
    if value is None:
        counts["missing_" + field] += 1
        return None
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
        raise ValueError("{} must be a finite number or null".format(field))
    if value < 0:
        if field == "cost_usd":
            counts["negative_cost_usd_unclassified"] += 1
            return value
        counts["negative_" + field + "_excluded"] += 1
        return None
    return value


def clean_rows(source_rows):
    counts = {
        "exact_duplicates_removed": 0,
        "service_case_variants_normalized": 0,
        "missing_p95_ms": 0,
        "missing_cost_usd": 0,
        "negative_cost_usd_unclassified": 0,
        "negative_p95_ms_excluded": 0,
    }
    labels = {}
    seen = set()
    rows = []

    for source in source_rows:
        if not isinstance(source, dict):
            raise ValueError("Each usage record must be an object")

        raw_service = source.get("service")
        if not isinstance(raw_service, str) or not raw_service.strip():
            raise ValueError("Each usage record must have a service name")
        normalized = raw_service.strip().casefold()
        service = labels.setdefault(normalized, raw_service.strip())
        service_case_variant = raw_service.strip() != service

        raw_date = source.get("date")
        try:
            parsed_date = date.fromisoformat(raw_date)
        except (TypeError, ValueError):
            raise ValueError("Each usage record must have a valid YYYY-MM-DD date")
        if parsed_date.isoformat() != raw_date:
            raise ValueError("Each usage record must have a valid YYYY-MM-DD date")

        requests = source.get("requests")
        errors = source.get("errors")
        if (isinstance(requests, bool) or not isinstance(requests, int) or requests < 0
                or isinstance(errors, bool) or not isinstance(errors, int) or errors < 0):
            raise ValueError("requests and errors must be non-negative integers")
        region = source.get("region")
        if not isinstance(region, str) or not region.strip():
            raise ValueError("Each usage record must have a region")

        row_counts = {key: 0 for key in counts if key not in (
            "exact_duplicates_removed", "service_case_variants_normalized"
        )}
        row = {
            "date": raw_date,
            "service": service,
            "region": region.strip(),
            "requests": requests,
            "errors": errors,
            "p95_ms": _optional_metric(source.get("p95_ms"), "p95_ms", row_counts),
            "cost_usd": _optional_metric(source.get("cost_usd"), "cost_usd", row_counts),
        }
        signature = json.dumps(row, sort_keys=True, separators=(",", ":"))
        if signature in seen:
            counts["exact_duplicates_removed"] += 1
            continue
        seen.add(signature)
        rows.append(row)
        if service_case_variant:
            counts["service_case_variants_normalized"] += 1
        for key, value in row_counts.items():
            counts[key] += value

    return rows, counts


def find_watch_signal(rows):
    if not rows:
        return None

    end = max(date.fromisoformat(row["date"]) for row in rows)
    recent_start = end - timedelta(days=6)
    previous_start = end - timedelta(days=13)
    buckets = {}

    for row in rows:
        day = date.fromisoformat(row["date"])
        if day < previous_start or day > end:
            continue
        window = "recent" if day >= recent_start else "previous"
        bucket = buckets.setdefault(row["service"], {
            "recent": {"requests": 0, "errors": 0, "days": set()},
            "previous": {"requests": 0, "errors": 0, "days": set()},
        })[window]
        bucket["requests"] += row["requests"]
        bucket["errors"] += row["errors"]
        bucket["days"].add(day)

    candidates = []
    for service, periods in buckets.items():
        recent = periods["recent"]
        previous = periods["previous"]
        if (len(recent["days"]) < 3 or len(previous["days"]) < 3
                or recent["requests"] == 0 or previous["requests"] == 0):
            continue
        recent_rate = recent["errors"] / recent["requests"]
        previous_rate = previous["errors"] / previous["requests"]
        candidates.append((recent_rate - previous_rate, service, recent_rate, previous_rate))

    worsening = [candidate for candidate in candidates if candidate[0] > 0]
    if not worsening:
        return None
    delta, service, recent_rate, previous_rate = max(worsening)
    return {
        "service": service,
        "change_percentage_points": round(delta * 100, 2),
        "recent_error_rate": recent_rate,
        "previous_error_rate": previous_rate,
        "through": end.isoformat(),
    }


def load_payload():
    source_rows = json.loads((ROOT / "service-usage.json").read_text(encoding="utf-8"))
    if not isinstance(source_rows, list):
        raise ValueError("service-usage.json must contain a JSON array")
    rows, counts = clean_rows(source_rows)
    return {
        "rows": rows,
        "services": sorted({row["service"] for row in rows}),
        "quality": counts,
        "watch": find_watch_signal(rows),
    }


class DashboardHandler(BaseHTTPRequestHandler):
    def _send(self, status, content_type, body):
        encoded = body.encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(encoded)))
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("X-Frame-Options", "DENY")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header(
            "Content-Security-Policy",
            "default-src 'self'; style-src 'self' 'unsafe-inline'; "
            "script-src 'self' 'unsafe-inline'; object-src 'none'; base-uri 'none'",
        )
        self.end_headers()
        self.wfile.write(encoded)

    def do_GET(self):
        path = urlsplit(self.path).path
        if path == "/":
            self._send(200, "text/html; charset=utf-8", (ROOT / "index.html").read_text(encoding="utf-8"))
        elif path == "/api/usage":
            self._send(200, "application/json; charset=utf-8", json.dumps(load_payload()))
        else:
            self._send(404, "text/plain; charset=utf-8", "Not found")

    def log_message(self, format_string, *args):
        print("{} - {}".format(self.address_string(), format_string % args))


if __name__ == "__main__":
    payload = load_payload()
    print("Loaded {} usage rows across {} services.".format(len(payload["rows"]), len(payload["services"])))
    host = os.environ.get("HOST", "127.0.0.1")
    port = int(os.environ.get("PORT", "8000"))
    print("Dashboard listening on {}:{}".format(host, port))
    ThreadingHTTPServer((host, port), DashboardHandler).serve_forever()
