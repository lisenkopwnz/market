"""Offline checks for per-product orchestration, not model arithmetic."""
import unittest
from unittest.mock import patch
from analysis.pipeline import DEFAULT_CSV, ProductMetrics, ProductAlert, Report, prepare_data, read_csv, request_yandex_gpt


class PerProductTests(unittest.TestCase):
    def test_every_product_is_requested_and_sorted(self):
        data = prepare_data(read_csv(DEFAULT_CSV))
        calls = []
        def fake(single, start, end):
            skus = {row.sku for row in single.rows}
            self.assertEqual(len(skus), 1)
            self.assertEqual((start, end), ("2026-10-06", "2026-10-08"))
            sku = next(iter(skus))
            calls.append(sku)
            metric = ProductMetrics(sku=sku, total_orders=0, total_revenue=0,
                total_ad_spend=0, latest_stock=0, period_days=3, daily_orders=0,
                ad_share_percent=None, stock_days=None)
            alerts = []
            if sku in {"BOX-10", "VASE-04"}:
                alerts = [ProductAlert(sku=sku, priority="high" if sku == "VASE-04" else "medium", reason="test", recommendation="test")]
            return Report(summary="test", metrics=[metric], alerts=alerts)
        with patch("analysis.pipeline.request_single_product", side_effect=fake):
            report = request_yandex_gpt(data)
        self.assertEqual(len(calls), 12)
        self.assertEqual(len(set(calls)), 12)
        self.assertEqual(len(report.metrics), 12)
        self.assertEqual([row.sku for row in report.alerts], ["VASE-04", "BOX-10"])

    def test_failure_does_not_return_partial_report(self):
        data = prepare_data(read_csv(DEFAULT_CSV))
        with patch("analysis.pipeline.request_single_product", side_effect=ValueError("bad response")):
            with self.assertRaises(RuntimeError):
                request_yandex_gpt(data)


if __name__ == "__main__":
    unittest.main()
