import unittest
from analysis.pipeline import Report, ProductAlert, ProductMetrics
from bot.formatting import format_report


class FormattingTests(unittest.TestCase):
    def test_grouped_report(self):
        metrics = [ProductMetrics(sku="BOX", total_orders=3, total_revenue=100,
            total_ad_spend=20, latest_stock=2, period_days=3, daily_orders=1,
            ad_share_percent=20, stock_days=2.67)]
        report = Report(summary="unused", metrics=metrics, alerts=[ProductAlert(
            sku="BOX", priority="high", reason="unused", recommendation="Организовать поставку")])
        text = format_report(report)
        self.assertIn("🔴 Срочно", text)
        self.assertIn("2,67", text)
        self.assertIn("20%", text)
        self.assertIn("Организовать поставку", text)
        self.assertNotIn("unused", text)
        self.assertLess(len(text), 3500)

    def test_no_alerts(self):
        text = format_report(Report(summary="unused", metrics=[], alerts=[]))
        self.assertIn("не обнаружено", text)
        self.assertNotIn("🔴", text)


if __name__ == "__main__":
    unittest.main()
