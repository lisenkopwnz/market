"""Compact Telegram presentation from validated report fields."""


def number(value):
    return f"{value:.2f}".rstrip("0").rstrip(".").replace(".", ",")


def format_report(report):
    metrics = {item.sku: item for item in report.metrics}
    lines = ["Сводка магазина", f"Проверено {len(metrics)} товаров, внимания требуют {len(report.alerts)}."]
    if not report.alerts:
        lines.extend(["", "Проблем по заданным правилам не обнаружено."])
    for priority, heading in [("high", "🔴 Срочно"), ("medium", "🟡 Требуют внимания"), ("low", "🔵 Низкий приоритет")]:
        items = [item for item in report.alerts if item.priority == priority]
        if not items:
            continue
        lines.extend(["", heading])
        if priority == "high":
            for alert in items:
                metric = metrics[alert.sku]
                parts = []
                if metric.total_revenue == 0 and metric.total_ad_spend > 0:
                    parts.append(f"потрачено {number(metric.total_ad_spend)} ₽ на рекламу без выручки")
                elif metric.ad_share_percent is not None and metric.ad_share_percent > 15:
                    parts.append(f"реклама — {number(metric.ad_share_percent)}% выручки")
                if metric.stock_days is not None and metric.stock_days < 7:
                    parts.append(f"запаса на {number(metric.stock_days)} дня")
                action = " ".join(alert.recommendation.split()).rstrip(".")
                lines.append(f"• {alert.sku}: {'; '.join(parts)} → {action}.")
        else:
            stock_items, ad_items = [], []
            for alert in items:
                metric = metrics[alert.sku]
                if metric.stock_days is not None and metric.stock_days < 7:
                    stock_items.append(f"• {alert.sku}: запаса на {number(metric.stock_days)} дня.")
                if metric.total_revenue == 0 and metric.total_ad_spend > 0:
                    ad_items.append(f"• {alert.sku}: реклама без выручки — {number(metric.total_ad_spend)} ₽.")
                elif metric.ad_share_percent is not None and metric.ad_share_percent > 15:
                    ad_items.append(f"• {alert.sku}: реклама — {number(metric.ad_share_percent)}% выручки.")
            if stock_items:
                lines.extend(stock_items + ["→ Запланировать поставки."])
            if ad_items:
                if stock_items:
                    lines.append("")
                lines.extend(ad_items + ["→ Проверить рекламные кампании."])
    lines.extend(["", "Пороги: реклама >15%, запас <7 дней."])
    return "\n".join(lines)
