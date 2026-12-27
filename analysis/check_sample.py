"""Offline check of saved model metrics against the unchanged sample CSV."""
import json
import sys
from math import isclose
from pathlib import Path

EXPECTED = {
    "LAMP-01": {"total_orders": 33, "total_revenue": 39600, "total_ad_spend": 3900, "latest_stock": 57, "period_days": 3, "ad_share_percent": 9.85, "stock_days": 5.18},
    "VASE-04": {"total_orders": 12, "total_revenue": 12000, "total_ad_spend": 1400, "latest_stock": 9, "period_days": 3, "ad_share_percent": 11.67, "stock_days": 2.25},
    "PILLOW-05": {"total_orders": 24, "total_revenue": 19200, "total_ad_spend": 1350, "latest_stock": 27, "period_days": 3, "ad_share_percent": 7.03, "stock_days": 3.38},
}


def main(path: Path) -> int:
    report = json.loads(path.read_text(encoding="utf-8-sig"))
    metrics = {row["sku"]: row for row in report["metrics"]}
    errors = []
    for sku, expected in EXPECTED.items():
        for field, value in expected.items():
            actual = metrics.get(sku, {}).get(field)
            if not isinstance(actual, (float, int)) or not isclose(actual, value, rel_tol=0, abs_tol=0.011):
                errors.append(f"{sku}.{field}: got {actual}, expected {value}")
    print("\n".join(errors) if errors else "Sample checks passed")
    return 1 if errors else 0


if __name__ == "__main__":
    raise SystemExit(main(Path(sys.argv[1])))
