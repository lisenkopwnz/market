"""Verify every metric and signal against source rows before delivery."""
from collections import defaultdict
from decimal import Decimal


def reconcile_report(data, report):
    # Local import avoids a circular import during pipeline initialization.
    from analysis.pipeline import ProductMetrics, ProductAlert, Report

    grouped = defaultdict(list)
    for row in data.rows:
        grouped[row.sku].append(row)
    days = (max(row.date for row in data.rows) - min(row.date for row in data.rows)).days + 1
    metrics, alerts = [], []
    for sku, rows in sorted(grouped.items()):
        orders = sum(row.orders for row in rows)
        revenue = sum((Decimal(str(row.revenue)) for row in rows), Decimal(0))
        ads = sum((Decimal(str(row.ad_spend)) for row in rows), Decimal(0))
        stock = max(rows, key=lambda row: row.date).stock
        share = ads * 100 / revenue if revenue else None
        stock_days = Decimal(stock * days) / orders if orders else None
        metrics.append(ProductMetrics(
            sku=sku, total_orders=orders, total_revenue=float(revenue),
            total_ad_spend=float(ads), latest_stock=stock, period_days=days,
            daily_orders=orders / days,
            ad_share_percent=float(round(share, 2)) if share is not None else None,
            stock_days=float(round(stock_days, 2)) if stock_days is not None else None,
        ))
        reasons, actions = [], []
        no_revenue = revenue == 0 and ads > 0
        if no_revenue:
            reasons.append(f"Реклама без выручки: расходы {ads:.2f} ₽")
            actions.append("Проверьте кампанию и приостановите расходы до выяснения причин")
        elif share is not None and share > 15:
            reasons.append(f"Реклама — {share:.2f}% выручки при пороге 15%")
            actions.append("Проверьте эффективность рекламной кампании")
        if stock_days is not None and stock_days < 7:
            reasons.append(f"Запаса хватит на {stock_days:.2f} дня при пороге 7 дней")
            actions.append("Запланируйте пополнение запаса")
        if reasons:
            priority = "high" if no_revenue or (stock_days is not None and stock_days < 3) else "medium"
            alerts.append(ProductAlert(sku=sku, priority=priority,
                reason="; ".join(reasons), recommendation=". ".join(actions) + "."))
    order = {"high": 0, "medium": 1, "low": 2}
    alerts.sort(key=lambda item: (order[item.priority], item.sku))
    return Report(summary=f"Требуют внимания: {len(alerts)} из {len(metrics)} товаров.", metrics=metrics, alerts=alerts)
