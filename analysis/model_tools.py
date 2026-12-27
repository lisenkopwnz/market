"""YandexGPT tool call followed by a structured recommendation."""
import json
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen


def chat(body, api_key):
    request = Request("https://ai.api.cloud.yandex.net/v1/chat/completions",
        data=json.dumps(body, ensure_ascii=False).encode(),
        headers={"Authorization": f"Api-Key {api_key}", "Content-Type": "application/json"})
    try:
        with urlopen(request, timeout=90) as response:
            payload = json.load(response)
    except HTTPError as exc:
        raise RuntimeError(f"YandexGPT HTTP {exc.code}") from exc
    except (URLError, TimeoutError) as exc:
        raise RuntimeError("YandexGPT недоступен или превышено время ожидания") from exc
    try:
        choice = payload["choices"][0]
        if choice.get("finish_reason") == "length":
            raise ValueError("Ответ модели обрезан")
        return choice["message"]
    except (KeyError, IndexError, TypeError) as exc:
        raise ValueError("Неожиданный формат ответа YandexGPT") from exc


def analyze_with_tool(data, start, end, model, api_key, prompt):
    from analysis.pipeline import Report
    from analysis.calculator import calculate_product, verify_answer
    sku = data.rows[0].sku
    messages = [
        {"role": "system", "content": prompt},
        {"role": "user", "content": json.dumps({"period_start": start, "period_end": end,
            "rows": data.model_dump(mode="json")["rows"]}, ensure_ascii=False)},
    ]
    tool = {"type": "function", "function": {"name": "calculate_product",
        "description": "Calculate exact metrics and threshold signals from the supplied source CSV for the current SKU.",
        "parameters": {"type": "object", "properties": {"sku": {"type": "string"}},
            "required": ["sku"], "additionalProperties": False}}}
    common = {"model": model, "temperature": 0, "max_tokens": 2000}
    message = chat({**common, "messages": messages, "tools": [tool], "tool_choice": "auto"}, api_key)
    calls = message.get("tool_calls") or []
    if not calls:
        messages.append({"role": "assistant", "content": message.get("content") or ""})
        messages.append({"role": "user", "content": "Сначала обязательно вызови calculate_product для текущего SKU. Не считай самостоятельно."})
        message = chat({**common, "messages": messages, "tools": [tool], "tool_choice": "auto"}, api_key)
        calls = message.get("tool_calls") or []
    if not calls:
        raise ValueError("Модель не вызвала калькулятор; непроверенный отчёт не отправлен")
    calculation = calculate_product(data, start, end)
    messages.append({"role": "assistant", "content": message.get("content"), "tool_calls": calls})
    for call in calls:
        function = call.get("function", {})
        args = json.loads(function.get("arguments", "{}"))
        if function.get("name") != "calculate_product" or args != {"sku": sku}:
            raise ValueError("Модель запросила недопустимый инструмент или SKU")
        messages.append({"role": "tool", "tool_call_id": call["id"],
            "content": json.dumps(calculation, ensure_ascii=False)})
    # Structured output and tools are sent in different API requests.
    output_format = {"type": "json_schema", "json_schema": {"name": "store_report", "schema": Report.model_json_schema()}}
    for attempt in range(2):
        answer = chat({**common, "messages": messages, "response_format": output_format}, api_key)
        try:
            report = Report.model_validate_json(answer.get("content") or "")
            return verify_answer(report, calculation)
        except ValueError as exc:
            if attempt:
                raise ValueError("Модель не сохранила результаты инструмента после повторного запроса") from exc
            messages.extend([{"role": "assistant", "content": answer.get("content") or ""},
                {"role": "user", "content": f"Исправь структуру и соответствие инструменту: {exc}. Скопируй metrics без изменений; alerts и priority должны соответствовать signals и priority инструмента."}])
