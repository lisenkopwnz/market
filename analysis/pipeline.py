"""CSV → validated data → YandexGPT → validated report."""

import csv
import json
import os
from datetime import date
from pathlib import Path
from typing import Literal
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

from pydantic import BaseModel, ConfigDict, Field

DEFAULT_CSV = Path(__file__).resolve().parents[1] / "data" / "sales.csv"


class SalesRow(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)
    date: date
    sku: str = Field(min_length=1)
    orders: int = Field(ge=0)
    revenue: float = Field(ge=0)
    ad_spend: float = Field(ge=0)
    stock: int = Field(ge=0)


class SalesData(BaseModel):
    model_config = ConfigDict(extra="forbid")
    rows: list[SalesRow] = Field(min_length=1)


class ProductMetrics(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)
    sku: str
    total_orders: int = Field(ge=0)
    total_revenue: float = Field(ge=0)
    total_ad_spend: float = Field(ge=0)
    latest_stock: int = Field(ge=0)
    period_days: int = Field(ge=1)
    daily_orders: float = Field(ge=0)
    ad_share_percent: float | None = Field(ge=0)
    stock_days: float | None = Field(ge=0)

class ProductAlert(BaseModel):
    model_config = ConfigDict(extra="forbid")
    sku: str
    priority: Literal["high", "medium", "low"]
    reason: str
    recommendation: str


class Report(BaseModel):
    model_config = ConfigDict(extra="forbid")
    summary: str
    metrics: list[ProductMetrics]
    alerts: list[ProductAlert]


def read_csv(path: Path) -> list[dict[str, str]]:
    """Read raw rows; do not calculate business metrics."""
    with path.open(encoding="utf-8-sig", newline="") as source:
        return list(csv.DictReader(source))


def prepare_data(rows: list[dict[str, str]]) -> SalesData:
    """Normalize and validate CSV records using Pydantic."""
    normalized = [
        {key.strip(): value.strip() if isinstance(value, str) else value
         for key, value in row.items() if isinstance(key, str)}
        for row in rows
    ]
    data = SalesData.model_validate({"rows": normalized})
    seen = set()
    for row in data.rows:
        key = (row.date, row.sku)
        if key in seen:
            raise ValueError(f"Повтор даты и SKU: {row.date}, {row.sku}")
        seen.add(key)
    return data


def request_single_product(data: SalesData, period_start: str, period_end: str) -> Report:
    """Ask the model to calculate metrics and return a structured report."""
    api_key = os.environ.get("YANDEX_API_KEY", "").strip()
    model_uri = os.environ.get("YANDEX_MODEL_URI", "").strip()
    folder_id = os.environ.get("YANDEX_FOLDER_ID", "").strip()
    if not model_uri and folder_id:
        model_uri = f"gpt://{folder_id}/yandexgpt-5.1"
    if not api_key or not model_uri:
        raise ValueError("Данные подготовлены. Для запроса задайте YANDEX_API_KEY и YANDEX_MODEL_URI (или YANDEX_FOLDER_ID).")
    prompt = (Path(__file__).parent / "prompt.txt").read_text(encoding="utf-8")
    body = {
        "model": model_uri,
        "messages": [
            {"role": "system", "content": prompt},
            {"role": "user", "content": json.dumps({
                "period_start": period_start, "period_end": period_end,
                "rows": data.model_dump(mode="json")["rows"],
            }, ensure_ascii=False)},
        ],
        "temperature": 0,
        "max_tokens": 2000,
        "response_format": {
            "type": "json_schema",
            "json_schema": {"name": "store_report", "schema": Report.model_json_schema()},
        },
    }
    request = Request(
        "https://ai.api.cloud.yandex.net/v1/chat/completions",
        data=json.dumps(body, ensure_ascii=False).encode("utf-8"),
        headers={"Authorization": f"Api-Key {api_key}", "Content-Type": "application/json"},
    )
    try:
        with urlopen(request, timeout=90) as response:
            result = json.load(response)
    except HTTPError as exc:
        raise RuntimeError(f"YandexGPT вернул HTTP {exc.code}") from exc
    except URLError as exc:
        raise RuntimeError("Не удалось связаться с YandexGPT") from exc
    try:
        report = Report.model_validate_json(result["choices"][0]["message"]["content"])
    except (KeyError, IndexError, TypeError, ValueError) as exc:
        raise ValueError("YandexGPT вернул ответ, не соответствующий схеме отчёта") from exc
    known_skus = {row.sku for row in data.rows}
    if any(alert.sku not in known_skus for alert in report.alerts):
        raise ValueError("YandexGPT вернул SKU, которого нет в CSV")
    metric_skus = [item.sku for item in report.metrics]
    if len(metric_skus) != len(set(metric_skus)) or set(metric_skus) != known_skus:
        raise ValueError("Модель должна вернуть показатели каждого SKU ровно один раз")
    if len({item.sku for item in report.alerts}) != len(report.alerts):
        raise ValueError("Модель вернула повторные сигналы для одного SKU")
    priority_order = {"high": 0, "medium": 1, "low": 2}
    report.alerts.sort(key=lambda item: (priority_order[item.priority], item.sku))
    return report


def request_yandex_gpt(data: SalesData) -> Report:
    """One independent model request per SKU; no business calculations in code."""
    grouped: dict[str, list[SalesRow]] = {}
    for row in data.rows:
        grouped.setdefault(row.sku, []).append(row)
    period_start = min(row.date for row in data.rows).isoformat()
    period_end = max(row.date for row in data.rows).isoformat()
    metrics: list[ProductMetrics] = []
    alerts: list[ProductAlert] = []
    for sku, rows in sorted(grouped.items()):
        print(f"YandexGPT: анализ {sku}", flush=True)
        try:
            result = request_single_product(
                SalesData(rows=sorted(rows, key=lambda row: row.date)),
                period_start, period_end,
            )
        except (ValueError, RuntimeError) as exc:
            raise RuntimeError(f"Не удалось проанализировать {sku}: {exc}. Полный отчёт не сформирован.") from exc
        metrics.extend(result.metrics)
        alerts.extend(result.alerts)
    if {item.sku for item in metrics} != set(grouped) or len(metrics) != len(grouped):
        raise ValueError("Не для всех товаров получен ответ модели")
    priority_order = {"high": 0, "medium": 1, "low": 2}
    alerts.sort(key=lambda item: (priority_order[item.priority], item.sku))
    return Report(
        summary=f"Проверено товаров: {len(metrics)}. Требуют внимания: {len(alerts)}.",
        metrics=metrics, alerts=alerts,
    )

def main(csv_path: Path = DEFAULT_CSV) -> Report:
    """Orchestrate reading, preparation and the AI request."""
    rows = read_csv(csv_path)
    data = prepare_data(rows)
    report = request_yandex_gpt(data)
    output = Path(__file__).resolve().parents[1] / "output" / "last_report.json"
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(report.model_dump_json(indent=2), encoding="utf-8")
    return report
