"""Regression: missing/wrong AI results must not affect delivered signals."""
from analysis.pipeline import DEFAULT_CSV, Report, prepare_data, read_csv
from analysis.verification import reconcile_report


def main():
    data = prepare_data(read_csv(DEFAULT_CSV))
    report = reconcile_report(data, Report(summary="Wrong AI summary", metrics=[], alerts=[]))
    expected = {
        "BOX-10": "high", "HOOK-11": "high", "VASE-04": "high",
        "CANDLE-06": "medium", "LAMP-01": "medium", "MUG-12": "medium",
        "PILLOW-05": "medium", "SHELF-09": "medium", "TRAY-12": "medium",
    }
    assert len(report.metrics) == 12
    assert {item.sku: item.priority for item in report.alerts} == expected
    assert [item.sku for item in report.alerts] == ["BOX-10", "HOOK-11", "VASE-04", "CANDLE-06", "LAMP-01", "MUG-12", "PILLOW-05", "SHELF-09", "TRAY-12"]
    metrics = {item.sku: item for item in report.metrics}
    assert metrics["LAMP-01"].ad_share_percent == 9.85
    assert metrics["LAMP-01"].stock_days == 5.18
    assert metrics["BOX-10"].stock_days == 2.67
    assert metrics["TRAY-12"].stock_days == 5.06
    assert metrics["HOOK-11"].stock_days is None
    assert metrics["HOOK-11"].ad_share_percent is None
    print("All 12 products checked; 9 signals, priorities and missing AI alerts verified")


if __name__ == "__main__":
    main()
