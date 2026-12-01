"""Mock script replay and actual OpenAI-compatible chat-completions calls."""
import json
from urllib.parse import urlsplit
import requests
from .settings import setting, is_public_demo

TOOLS = [
    {"type": "function", "function": {"name": name, "description": description,
        "parameters": {"type": "object", "properties": {"order_id": {"type": "string"}},
                       "required": ["order_id"], "additionalProperties": False}}}
    for name, description in [("query_order", "查询演示订单"), ("cancel_order", "取消演示订单")]
]

SYSTEM = """你是中文订单演示助手。只能使用提供的工具查询或取消合成演示订单。信息不足需澄清，工具失败须如实说明。每次最终回复必须是 JSON 对象，包含 intent 和 response 字符串。intent 取 query_order、cancel_order、clarify、help、multi_intent 中最合适者。不要编造工具结果。"""


class ProviderError(RuntimeError):
    def __init__(self, message, calls=None):
        super().__init__(message)
        self.calls = calls or []


def execute_tool(name, arguments, orders):
    """In-memory synthetic tool state is reset for each scenario."""
    order_id = str(arguments.get("order_id", ""))
    if name not in {"query_order", "cancel_order"}:
        return {"ok": False, "error": "未知工具"}
    if order_id == "FAIL":
        return {"ok": False, "error": "模拟工具不可用"}
    if order_id not in orders:
        return {"ok": False, "error": "未找到演示订单"}
    if name == "cancel_order":
        orders[order_id]["status"] = "已取消"
    return {"ok": True, "order_id": order_id, **orders[order_id]}


class MockProvider:
    """Replay synthetic fixtures; this is deliberately not a model."""
    def respond(self, turn, history, orders):
        fixture = turn.get("mock", {})
        calls = []
        scripted = fixture.get("calls") or ([{"name": fixture["tool"], "arguments": fixture.get("args", {})}] if fixture.get("tool") else [])
        for call in scripted:
            args = call.get("arguments", {})
            calls.append({"name": call["name"], "arguments": args,
                          "result": execute_tool(call["name"], args, orders)})
        return {"intent": fixture.get("intent", ""), "assistant": fixture.get("response", ""), "tools": calls}


class OpenAIProvider:
    def __init__(self, model="", base_url=""):
        if is_public_demo():
            raise ValueError("公开演示模式仅支持 Mock，真实模型调用已在服务器端禁用。")
        self.model = model.strip() or str(setting("OPENAI_MODEL", "")).strip()
        self.base_url = (base_url.strip() or str(setting("OPENAI_BASE_URL", "https://api.openai.com/v1"))).rstrip("/")
        self.api_key = str(setting("OPENAI_API_KEY", "")).strip()
        if not self.api_key or not self.model:
            raise ValueError("真实模型需要设置 OPENAI_API_KEY 和模型名称（或 OPENAI_MODEL）。")
        parts = urlsplit(self.base_url)
        if parts.scheme not in {"http", "https"} or not parts.netloc or parts.query or parts.fragment:
            raise ValueError("Base URL 须为 http(s) URL，且不含查询参数或片段。")

    def respond(self, turn, history, orders):
        messages = [{"role": "system", "content": SYSTEM}] + list(history) + [{"role": "user", "content": turn["user"]}]
        calls = []
        for _ in range(6):
            try:
                response = requests.post(self.base_url + "/chat/completions", headers={"Authorization": "Bearer " + self.api_key},
                    json={"model": self.model, "messages": messages, "tools": TOOLS, "temperature": 0}, timeout=45)
            except requests.RequestException as exc:
                raise ProviderError(f"模型请求失败（{type(exc).__name__}）", calls) from exc
            if not response.ok:
                raise ProviderError(f"模型 API 返回 HTTP {response.status_code}，请检查配置及服务状态。", calls)
            try:
                message = response.json()["choices"][0]["message"]
            except (ValueError, KeyError, IndexError, TypeError) as exc:
                raise ProviderError("模型 API 返回格式不符合 Chat Completions。", calls) from exc
            tool_calls = message.get("tool_calls") or []
            if not tool_calls:
                try:
                    result = json.loads(message.get("content") or "")
                    if not isinstance(result, dict) or not isinstance(result.get("intent"), str) or not isinstance(result.get("response"), str):
                        raise ValueError("invalid structured response")
                except (ValueError, TypeError) as exc:
                    raise ProviderError("模型最终回复不是包含 intent 和 response 的 JSON 对象。", calls) from exc
                return {"intent": result["intent"], "assistant": result["response"], "tools": calls}
            messages.append(message)
            for call in tool_calls:
                function = call.get("function", {})
                try:
                    args = json.loads(function.get("arguments", "{}"))
                    if not isinstance(args, dict):
                        raise ValueError("arguments must be an object")
                except (ValueError, TypeError):
                    args = {}
                name = function.get("name", "")
                result = execute_tool(name, args, orders)
                calls.append({"name": name, "arguments": args, "result": result})
                messages.append({"role": "tool", "tool_call_id": call.get("id", ""), "content": json.dumps(result, ensure_ascii=False)})
        raise ProviderError("模型工具调用超过上限（每轮最多 6 次请求）。", calls)
