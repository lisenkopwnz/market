"""Trusted calculator called through the model's function-calling protocol."""
from datetime import date
from decimal import Decimal


def calculate_product(data, start, end):
    from analysis.pipeline import ProductMetrics
    rows = data.rows
    sku = rows[0].sku
    if {row.sku for row in rows} != {sku}:
        raise ValueError("Calculator accepts one SKU")
    days = (date.fromisoformat(end) - date.fromisoformat(start)).days + 1
    if days < 1:
        raise ValueError("Invalid period")
    orders = sum(row.orders for row in rows)
    revenue = sum((Decimal(str(row.revenue)) for row in rows), Decimal(0))
    ads = sum((Decimal(str(row.ad_spend)) for row in rows), Decimal(0))
    stock = max(rows, key=lambda row: row.date).stock
    share = ads * 100 / revenue if revenue else None
    stock_days = Decimal(stock * days) / orders if orders else None
    signals = []
    if revenue == 0 and ads > 0:
        signals.append("ads_without_revenue")
    elif share is not None and share > 15:
        signals.append("high_ad_share")
    if stock_days is not None and stock_days < 7:
        signals.append("low_stock")
    priority = "high" if "ads_without_revenue" in signals or (stock_days is not None and stock_days < 3) else "medium"
    metric = ProductMetrics(sku=sku, total_orders=orders, total_revenue=float(revenue),
        total_ad_spend=float(ads), latest_stock=stock, period_days=days,
        daily_orders=round(orders / days, 2),
        ad_share_percent=float(round(share, 2)) if share is not None else None,
        stock_days=float(round(stock_days, 2)) if stock_days is not None else None)
    return {"metrics": metric.model_dump(), "signals": signals, "priority": priority if signals else None}


def verify_answer(report, calculation):
    from analysis.pipeline import ProductMetrics
    metric = ProductMetrics.model_validate(calculation["metrics"])
    if report.metrics != [metric]:
        raise ValueError("Модель изменила результаты калькулятора")
    expected = 1 if calculation["signals"] else 0
    if len(report.alerts) != expected:
        raise ValueError("Модель пропустила сигнал или добавила лишний")
    if expected:
        alert = report.alerts[0]
        if alert.sku != metric.sku or alert.priority != calculation["priority"]:
            raise ValueError("Модель изменила SKU или приоритет")
        reasons = []
        for signal in calculation["signals"]:
            if signal == "ads_without_revenue":
                reasons.append(f"Реклама без выручки: расходы {metric.total_ad_spend:.2f} ₽")
            elif signal == "high_ad_share":
                reasons.append(f"Доля рекламы {metric.ad_share_percent:.2f}% (порог 15%)")
            elif signal == "low_stock":
                reasons.append(f"Запас на {metric.stock_days:.2f} дня (порог 7 дней)")
        alert.reason = "; ".join(reasons)
    return report
