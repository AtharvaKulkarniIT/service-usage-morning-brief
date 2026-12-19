import unittest
from datetime import date, timedelta

from server import clean_rows, find_watch_signal


class DataHandlingTests(unittest.TestCase):
    def test_normalizes_and_counts_known_data_issues(self):
        record = {
            "date": "2026-10-19",
            "service": "payments-api",
            "region": "ap-south-1",
            "requests": 100,
            "errors": 2,
            "p95_ms": None,
            "cost_usd": -3.0,
        }
        rows, counts = clean_rows([
            record,
            dict(record),
            {**record, "service": "Payments-API", "requests": 50, "cost_usd": 4.0},
        ])

        self.assertEqual(len(rows), 2)
        self.assertEqual({row["service"] for row in rows}, {"payments-api"})
        self.assertEqual(counts["exact_duplicates_removed"], 1)
        self.assertEqual(counts["service_case_variants_normalized"], 1)
        self.assertEqual(counts["missing_p95_ms"], 2)
        self.assertEqual(counts["negative_cost_usd_unclassified"], 1)
        self.assertEqual({row["cost_usd"] for row in rows}, {-3.0, 4.0})

    def test_finds_service_with_worsening_error_rate(self):
        last_day = date(2026, 10, 30)
        rows = []
        for offset in range(13, -1, -1):
            day = last_day - timedelta(days=offset)
            rows.append({
                "date": day.isoformat(),
                "service": "auth-api",
                "requests": 100,
                "errors": 0 if offset >= 7 else 5,
            })

        signal = find_watch_signal(rows)

        self.assertEqual(signal["service"], "auth-api")
        self.assertEqual(signal["change_percentage_points"], 5.0)


if __name__ == "__main__":
    unittest.main()
