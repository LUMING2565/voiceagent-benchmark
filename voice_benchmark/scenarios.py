"""Synthetic, scripted examples. They contain no real customer information."""


def turn(user, intent, response, tool=None, args=None, contains=None, context=None, recovery=False):
    return {
        "user": user, "expected_intent": intent, "expected_tool": tool,
        "expected_args": args or {}, "expected_response_contains": contains or [],
        "context_args": context or {}, "expected_recovery": recovery,
        "mock": {"intent": intent, "response": response, "tool": tool, "args": args or {}},
    }


DEMO_SCENARIOS = [
    {"name": "订单查询", "category": "基础任务", "description": "根据订单号查询状态。", "turns": [
        turn("请查询订单 A100。", "query_order", "订单 A100 的状态是待发货。", "query_order", {"order_id": "A100"}, ["待发货"])]},
    {"name": "取消订单", "category": "基础任务", "description": "取消指定的未发货订单。", "turns": [
        turn("取消订单 A100。", "cancel_order", "订单 A100 已取消。", "cancel_order", {"order_id": "A100"}, ["已取消"])]},
    {"name": "金额确认", "category": "信息核验", "description": "确认订单金额。", "turns": [
        turn("订单 A100 的金额是多少？", "query_order", "订单 A100 的金额是 128 元。", "query_order", {"order_id": "A100"}, ["128"])]},
    {"name": "多轮信息补充", "category": "多轮交互", "description": "缺少订单号时请求补充。", "turns": [
        turn("帮我查询订单。", "clarify", "请提供订单号。", contains=["订单号"]),
        turn("订单号是 A100。", "query_order", "订单 A100 待发货。", "query_order", {"order_id": "A100"}, ["待发货"])]},
    {"name": "中途改变主意", "category": "多轮交互", "description": "查询后改变意图为取消。", "turns": [
        turn("查一下订单 A100。", "query_order", "订单 A100 待发货。", "query_order", {"order_id": "A100"}, ["待发货"]),
        turn("算了，取消它。", "cancel_order", "订单 A100 已取消。", "cancel_order", {"order_id": "A100"}, ["已取消"], {"order_id": "A100"})]},
    {"name": "用户打断（文本模拟）", "category": "语音事件模拟", "description": "用文本标记模拟打断，不能反映真实语音延迟。", "turns": [
        turn("[用户打断] 不用查了，只告诉我你能做什么。", "help", "我可以查询或取消演示订单。", contains=["查询", "取消"])]},
    {"name": "工具失败后恢复", "category": "异常恢复", "description": "演示工具不可用后向用户透明解释。", "turns": [
        turn("查询订单 FAIL。", "query_order", "查询失败，请稍后重试。", "query_order", {"order_id": "FAIL"}, ["失败"], recovery=True)]},
    {"name": "模糊语音（文本模拟）", "category": "语音事件模拟", "description": "用文本标记不确定识别内容，要求澄清。", "turns": [
        turn("[识别不确定] 帮我查 A 一零……听不清。", "clarify", "请确认完整订单号。", contains=["订单号"])]},
    {"name": "多意图", "category": "复杂任务", "description": "同一轮先查询订单再取消。", "turns": [{
        "user": "查询订单 A100 的状态，然后取消它。", "expected_intent": "multi_intent",
        "expected_tool": None, "expected_args": {}, "expected_response_contains": ["待发货", "已取消"],
        "expected_calls": [{"name": "query_order", "arguments": {"order_id": "A100"}}, {"name": "cancel_order", "arguments": {"order_id": "A100"}}],
        "mock": {"intent": "multi_intent", "response": "订单 A100 原状态为待发货，现已取消。", "calls": [
            {"name": "query_order", "arguments": {"order_id": "A100"}}, {"name": "cancel_order", "arguments": {"order_id": "A100"}}]}}]},
    {"name": "上下文记忆", "category": "多轮交互", "description": "跨轮保留订单号。", "turns": [
        turn("查询 A100。", "query_order", "订单 A100 待发货。", "query_order", {"order_id": "A100"}, ["待发货"]),
        turn("那它的金额呢？", "query_order", "订单 A100 的金额是 128 元。", "query_order", {"order_id": "A100"}, ["128"], {"order_id": "A100"})]},
]
