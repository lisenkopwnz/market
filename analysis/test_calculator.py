import json
import unittest
from unittest.mock import patch
from analysis.pipeline import DEFAULT_CSV, SalesData, Report, prepare_data, read_csv
from analysis.calculator import calculate_product, verify_answer
from analysis.model_tools import analyze_with_tool


class CalculatorTests(unittest.TestCase):
    def setUp(self):
        self.data = prepare_data(read_csv(DEFAULT_CSV))

    def product(self, sku):
        return SalesData(rows=[row for row in self.data.rows if row.sku == sku])

    def test_all_products(self):
        expected = {"BOX-10":"high", "HOOK-11":"high", "VASE-04":"high", "CANDLE-06":"medium", "LAMP-01":"medium", "MUG-12":"medium", "PILLOW-05":"medium", "SHELF-09":"medium", "TRAY-12":"medium"}
        actual = {}
        for sku in {row.sku for row in self.data.rows}:
            result = calculate_product(self.product(sku), "2026-10-06", "2026-10-08")
            if result["signals"]:
                actual[sku] = result["priority"]
        self.assertEqual(actual, expected)
        plate = calculate_product(self.product("PLATE-07"), "2026-10-06", "2026-10-08")
        self.assertEqual(plate["metrics"]["ad_share_percent"], 8.21)
        self.assertEqual(plate["metrics"]["stock_days"], 7.15)
        vase = calculate_product(self.product("VASE-04"), "2026-10-06", "2026-10-08")
        self.assertEqual(vase["metrics"]["ad_share_percent"], 11.67)

    def test_tool_protocol_and_retry(self):
        data = self.product("VASE-04")
        calc = calculate_product(data, "2026-10-06", "2026-10-08")
        good = {"summary":"test", "metrics":[calc["metrics"]], "alerts":[{"sku":"VASE-04", "priority":"high", "reason":"wrong text 18%", "recommendation":"Организовать поставку"}]}
        bad = {**good, "alerts": []}
        tool_call = {"content":None, "tool_calls":[{"id":"call1", "type":"function", "function":{"name":"calculate_product", "arguments":'{"sku":"VASE-04"}'}}]}
        with patch("analysis.model_tools.chat", side_effect=[tool_call, {"content":json.dumps(bad)}, {"content":json.dumps(good)}]) as mock:
            result = analyze_with_tool(data, "2026-10-06", "2026-10-08", "mock", "fake", "prompt")
            self.assertEqual(mock.call_count, 3)
            self.assertIn("2.25", result.alerts[0].reason)
            self.assertNotIn("18%", result.alerts[0].reason)
            final_body = mock.call_args.args[0]
            self.assertNotIn("tools", final_body)
            self.assertTrue(any(message["role"] == "tool" for message in final_body["messages"]))

    def test_wrong_metrics_rejected(self):
        calc = calculate_product(self.product("LAMP-01"), "2026-10-06", "2026-10-08")
        wrong = dict(calc["metrics"], ad_share_percent=13.33)
        with self.assertRaises(ValueError):
            verify_answer(Report(summary="test", metrics=[wrong], alerts=[]), calc)


if __name__ == "__main__":
    unittest.main()
