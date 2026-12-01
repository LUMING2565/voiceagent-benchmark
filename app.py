"""VoiceAgent Benchmark: local, transparent multi-turn evaluation workbench."""
from __future__ import annotations

import json
from datetime import datetime

import pandas as pd
import plotly.express as px
import streamlit as st

from voice_benchmark import backend as db
from voice_benchmark.schemas import Scenario

st.set_page_config(page_title="VoiceAgent Benchmark", page_icon="🎙️", layout="wide")

st.markdown("""<style>
.stApp { background: #f6f8fc; color: #17233c; }
[data-testid="stSidebar"] { background: #101b35; }
[data-testid="stSidebar"] * { color: #e5eafa; }
.block-container { padding-top: 2rem; max-width: 1450px; }
h1, h2, h3 { color: #17233c; letter-spacing: -.03em; }
div[data-testid="stMetric"] { background: white; border: 1px solid #e4eaf3; padding: 18px; border-radius: 14px; box-shadow: 0 4px 20px #24365c09; }
div[data-testid="stMetricLabel"] { color: #63718a; }
div.stButton > button, div.stDownloadButton > button { border-radius: 9px; }
.eyebrow { font-size: 12px; font-weight: 700; letter-spacing: .16em; color: #526fea; text-transform: uppercase; }
.subtle { color: #69758c; margin-top: -.5rem; margin-bottom: 1.2rem; }
.hero { background: linear-gradient(115deg,#172d58,#364eaa); padding: 25px 28px; border-radius: 16px; color: white; margin-bottom: 20px; }
.hero h2 { color:white; margin: 0 0 5px 0; }.hero p { color:#dce5ff; margin:0; }
@media (max-width: 640px) {
  .block-container { padding: 1rem 1rem 3rem; }
  .hero { padding: 20px; }
  div[data-testid="stMetric"] { padding: 12px; }
  h1 { font-size: 1.8rem !important; }
}
</style>""", unsafe_allow_html=True)

try:
    db.init_db()
except Exception as exc:
    st.error(f"初始化数据库失败：{exc}")
    st.stop()

PAGES = ["评测总览", "测试场景管理", "Agent 配置", "多轮对话测试", "工具调用轨迹", "自动评测", "Bad Case 分析", "模型版本对比", "评测报告"]
METRIC_NAMES = {
    "Task Success Rate": "任务成功率 (TSR)", "Intent Accuracy": "意图识别准确率",
    "Tool Selection Accuracy": "工具选择准确率", "Argument Accuracy": "参数准确率",
    "Context Retention": "上下文保持率", "Failure Recovery Rate": "失败恢复率",
    "Average Tool Calls": "平均工具调用次数", "Task Completion Time": "任务完成时间（秒）",
    "tsr": "任务成功率 (TSR)", "task_success_rate": "任务成功率 (TSR)",
    "intent_accuracy": "意图识别准确率", "tool_selection_accuracy": "工具选择准确率",
    "argument_accuracy": "参数准确率", "context_retention": "上下文保持率",
    "failure_recovery_rate": "失败恢复率", "average_tool_calls": "平均工具调用次数",
    "task_completion_time": "任务完成时间（秒）", "avg_tool_calls": "平均工具调用次数",
    "avg_task_completion_time": "任务完成时间（秒）",
}
CASE_TYPES = ["意图错误", "参数错误", "工具选择错误", "上下文丢失", "重复调用", "任务中断", "任务未完成", "打断处理", "其他"]

def title(kicker, heading, subtitle):
    st.markdown(f'<div class="eyebrow">{kicker}</div>', unsafe_allow_html=True)
    st.title(heading)
    st.markdown(f'<p class="subtle">{subtitle}</p>', unsafe_allow_html=True)

def notify_error(exc):
    st.error(f"操作失败：{exc}")

def metric_label(key):
    return METRIC_NAMES.get(key, key.replace('_', ' ').title())

def metric_text(key, item):
    val = item.get("value") if isinstance(item, dict) else item
    if val is None:
        return "N/A"
    try:
        if any(term in key.lower() for term in ("rate", "accuracy", "retention", "tsr")):
            return f"{val:.1%}"
        return f"{val:.2f}"
    except (TypeError, ValueError):
        return str(val)

def options(label, rows, key, display=None):
    if not rows:
        st.info("暂无数据，请先创建场景并运行评测。")
        return None
    mapping = {int(row['id']): row for row in rows}
    chosen = st.selectbox(label, list(mapping), format_func=lambda i: display(mapping[i]) if display else f"#{i} · {mapping[i].get('name', '')}", key=key)
    return mapping[chosen]

def choose_run(key, label="选择评测运行"):
    return options(label, db.list_runs(), key, lambda r: f"#{r['id']} · {r.get('name', '')} · {r.get('provider', '')} · {str(r.get('created_at', ''))[:19]}")

def show_metrics(metrics):
    if not metrics:
        st.info("本次运行没有可计算的指标。")
        return
    for start in range(0, len(metrics), 4):
        chunk = list(metrics.items())[start:start + 4]
        for col, (key, value) in zip(st.columns(4), chunk):
            with col:
                st.metric(metric_label(key), metric_text(key, value))
                if isinstance(value, dict):
                    st.caption(f"统计依据：{value.get('numerator', '—')} / {value.get('denominator', '—')}")

def result_table(run):
    rows = run.get('scenario_results', [])
    if not rows:
        st.info("暂无场景结果。")
        return
    st.dataframe(pd.DataFrame([{ "场景": r.get('scenario_name'), "状态": r.get('status'), "耗时（秒）": r.get('duration_seconds'), "轮数": len(r.get('turns', [])) } for r in rows]), use_container_width=True, hide_index=True)

def home():
    title("VOICE AGENT BENCHMARK", "语音 Agent 评测工作台", "面向多轮任务、工具调用与异常恢复的可追溯评测 Demo。")
    st.markdown('<div class="hero"><h2>让每一次评测都有依据</h2><p>从测试场景到逐轮轨迹、Bad Case 和模型对比，一站式观察 Agent 的任务表现。</p></div>', unsafe_allow_html=True)
    scenarios, runs, cases = db.list_scenarios(), db.list_runs(), db.get_bad_cases()
    mode_notice = ("当前为公开演示模式，仅允许 Mock；真实 API 调用已禁用。" if db.is_public_demo() else "当前首页按钮使用 Mock；如需真实模型，可在「Agent 配置」中另行接入。")
    st.info(f"{mode_notice} Mock 无需 API Key，回放合成场景中预设的响应与本地模拟工具结果，不代表真实模型能力。")
    if st.button("一键运行 Mock 演示", type="primary", disabled=not scenarios, help="运行当前场景列表，结果会保存到 SQLite。"):
        try:
            with st.spinner("正在运行合成测试场景…"):
                run_id = db.run_benchmark(name=f"Mock 演示 {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}", provider="mock", scenario_ids=[s['id'] for s in scenarios])
            st.session_state['last_run_id'] = run_id
            st.success(f"Mock 演示已完成：运行 #{run_id}。以下展示的是合成数据的评测结果。")
            runs, cases = db.list_runs(), db.get_bad_cases()
        except Exception as exc:
            notify_error(exc)
    if not scenarios:
        st.warning("当前没有可运行场景，请先到「测试场景管理」导入或创建场景。")
    cols = st.columns(4)
    for col, (label, value) in zip(cols, [("测试场景", len(scenarios)), ("评测运行", len(runs)), ("Bad Cases", len(cases)), ("回归样本", sum(bool(c.get('in_regression')) for c in cases))]):
        col.metric(label, value)
    st.subheader("最近一次评测指标")
    if runs:
        latest = db.get_run(runs[-1]['id'])
        source = "Mock 模拟结果" if latest.get('provider') == 'mock' else "真实 API 调用结果（工具在本地合成环境中执行）"
        st.caption(f"#{latest['id']} · {latest.get('name')} · {source}。N/A 表示没有适用样本，并非零分。")
        show_metrics(latest.get('metrics', {}))
    else:
        st.caption("运行演示后显示任务成功率、意图与工具准确率、上下文保持等八项指标。")

    st.subheader("测试场景")
    st.caption("首次运行内置 10 个合成示例；下表为当前数据库中的实际场景，可在「测试场景管理」编辑。")
    if scenarios:
        st.dataframe(pd.DataFrame([{"场景": s.get('name'), "分类": s.get('category'), "轮数": len(s.get('turns', [])), "说明": s.get('description')} for s in scenarios]), use_container_width=True, hide_index=True)
    else:
        st.caption("暂无测试场景。")

    st.subheader("如何使用")
    st.markdown("1. 点击上方 **一键运行 Mock 演示**，查看指标与场景结果。\n2. 在侧栏打开 **多轮对话测试**、**工具调用轨迹**，检查每一轮的输入、输出和工具结果。\n3. 在 **Bad Case 分析** 记录根因并加入回归集；使用 **模型版本对比** 和 **评测报告** 查看或导出结果。\n4. 如需真实模型，在 **Agent 配置** 中选择 OpenAI 兼容接口并由部署者安全设置环境变量。")
    with st.expander("项目介绍与技术架构"):
        st.markdown("本项目展示语音 Agent 的文本任务评测流程，覆盖意图理解、上下文保持、工具调用、任务完成和异常恢复。当前未接入音频输入或实时全双工；涉及语音与打断的事件仅为文本模拟。\n\n**技术栈：** Python · Streamlit · Pandas · Plotly · SQLite · SQLAlchemy · Pydantic · Pytest。场景、配置、运行结果及人工标注保存在 SQLite；规则评测根据场景中的预期计算指标。Mock 和真实 API 结果均保留来源。")
    st.warning("数据保存提示：本地运行时数据保存在 SQLite；云端部署的文件系统可能重启或重新部署后重置。公开演示中的数据还可能被其他访客看到或修改，请勿输入密钥、隐私或真实客户数据；重要报告请及时导出。")
    st.subheader("最近的评测")
    if runs:
        recent = [{"运行": r.get('name'), "来源": "Mock 模拟" if r.get('provider') == 'mock' else "真实 API", "模型": r.get('model'), "创建时间（UTC）": r.get('created_at'), "场景数": len(r.get('scenario_results', []))} for r in reversed(runs)]
        st.dataframe(pd.DataFrame(recent), use_container_width=True, hide_index=True)
    else:
        st.caption("还没有评测记录。点击上方按钮运行示例。")

SCENARIO_EXAMPLE = {"name": "查询订单", "category": "任务执行", "description": "合成示例：查询演示订单。", "turns": [{"user": "查询订单 A100。", "expected_intent": "query_order", "expected_tool": "query_order", "expected_args": {"order_id": "A100"}, "expected_response_contains": ["待发货"], "mock": {"intent": "query_order", "response": "订单 A100 待发货。", "tool": "query_order", "args": {"order_id": "A100"}}}]}

def scenarios_page():
    title("SCENARIOS", "测试场景管理", "使用结构化多轮用例定义预期，并持久化到本地数据库。")
    scenarios = db.list_scenarios()
    if scenarios:
        st.dataframe(pd.DataFrame([{"ID": s['id'], "场景": s.get('name'), "分类": s.get('category'), "描述": s.get('description'), "轮数": len(s.get('turns', []))} for s in scenarios]), use_container_width=True, hide_index=True)
    else:
        st.info("还没有场景。请创建一个或导入 JSON。")
    mode = st.radio("编辑方式", ["新建", "编辑已有场景", "JSON 文件导入"], horizontal=True)
    selected = None
    if mode == "编辑已有场景":
        selected = options("场景", scenarios, "edit_scenario")
        if not selected:
            return
    if mode == "JSON 文件导入":
        uploaded = st.file_uploader("选择包含一个场景对象或场景对象数组的 JSON 文件", type=["json"])
        if uploaded and st.button("导入场景", type="primary"):
            try:
                data = json.load(uploaded)
                rows = data if isinstance(data, list) else [data]
                if not rows:
                    raise ValueError("文件中没有场景")
                # Validate the whole batch before the first write; imports always create new records.
                rows = [Scenario.model_validate({**row, 'id': None}).model_dump(exclude={'id'}) for row in rows]
                for row in rows:
                    db.save_scenario(row)
                st.success(f"已导入 {len(rows)} 个场景。")
                st.rerun()
            except Exception as exc:
                notify_error(exc)
        return
    st.caption("每轮填写用户输入、预期意图、工具、参数及响应关键词；mock 字段仅用于演示，不代表真实模型输出。")
    default = selected or SCENARIO_EXAMPLE
    raw = st.text_area("场景 JSON", value=json.dumps(default, ensure_ascii=False, indent=2), height=420, key=f"scenario_json_{selected['id'] if selected else 'new'}")
    left, right = st.columns(2)
    if left.button("保存场景", type="primary"):
        try:
            data = json.loads(raw)
            if selected:
                data['id'] = selected['id']
            else:
                data.pop('id', None)
            db.save_scenario(data)
            st.success("场景已保存。")
            st.rerun()
        except Exception as exc:
            notify_error(exc)
    if selected and right.button("删除此场景"):
        try:
            db.delete_scenario(selected['id'])
            st.rerun()
        except Exception as exc:
            notify_error(exc)

def config_page():
    title("AGENT CONFIG", "Agent 配置", "选择模拟或真实 Provider；密钥只从环境变量读取，不存入数据库。")
    if db.is_public_demo():
        st.warning("当前是公开演示模式：仅允许执行 Mock 评测，真实 API 调用已在服务端禁用。")
    configs = db.list_configs()
    if not configs:
        st.info("还没有 Agent 配置。下面的默认表单可直接保存一个 Mock 配置，用于开始演示。")
    mode = st.radio("配置", ["新建", "编辑已有配置"], horizontal=True)
    selected = options("选择配置", configs, "edit_config") if mode == "编辑已有配置" else None
    if mode == "编辑已有配置" and not selected:
        return
    selected = selected or {}
    with st.form("config_form"):
        name = st.text_input("配置名称", value=selected.get('name', 'Demo Mock'))
        providers = ['mock', 'openai']
        provider = st.selectbox("Provider", providers, index=providers.index(selected.get('provider', 'mock')))
        model = st.text_input("模型名称", value=selected.get('model', ''))
        base_url = st.text_input("API Base URL（可选）", value=selected.get('base_url', ''), help="请仅使用可信服务地址。密钥通过 OPENAI_API_KEY 环境变量提供。")
        saved = st.form_submit_button("保存配置", type="primary")
    if saved:
        try:
            data = dict(name=name, provider=provider, model=model, base_url=base_url)
            if selected.get('id'):
                data['id'] = selected['id']
            db.save_config(data)
            st.success("配置已保存。")
            st.rerun()
        except Exception as exc:
            notify_error(exc)
    if selected.get('id') and st.button("删除配置"):
        try:
            db.delete_config(selected['id'])
            st.rerun()
        except Exception as exc:
            notify_error(exc)
    st.info("Mock 使用场景中预设的合成输出。非公开模式下，真实调用需要设置 OPENAI_API_KEY、模型及兼容接口；调用会产生网络请求与可能的费用。")

def execute(name, config, ids):
    if not config:
        st.error("请先在 Agent 配置中创建配置。")
        return None
    if not ids:
        st.error("请至少选择一个测试场景。")
        return None
    try:
        with st.spinner("正在执行评测，请稍候…"):
            run_id = db.run_benchmark(name=name, provider=config['provider'], model=config.get('model', ''), base_url=config.get('base_url', ''), scenario_ids=ids, config_id=config['id'])
        st.session_state['last_run_id'] = run_id
        st.success(f"评测完成，运行编号 #{run_id}。")
        return run_id
    except Exception as exc:
        notify_error(exc)
        return None

def conversation_page():
    title("CONVERSATION", "多轮对话测试", "按场景依次执行测试，查看每轮输入、响应和检查结果。")
    st.info("本页运行预设文本轮次；音频和打断事件若出现，仅为模拟，不具备实时全双工能力。")
    scenarios = db.list_scenarios()
    scenario = options("选择测试场景", scenarios, "conversation_scenario")
    config = options("选择 Agent 配置", db.list_configs(), "conversation_config")
    if scenario:
        with st.expander("查看场景轮次"):
            for i, turn in enumerate(scenario.get('turns', []), 1):
                st.write(f"**第 {i} 轮：** {turn.get('user', '')}")
    if st.button("运行此场景", type="primary") and scenario:
        execute(f"单场景 · {scenario['name']}", config, [scenario['id']])
    run = choose_run("conversation_run", "查看历史对话")
    if run:
        detail = db.get_run(run['id'])
        st.caption(f"Provider: {detail.get('provider')} · {'模拟结果' if detail.get('provider') == 'mock' else '真实调用结果'}")
        for result in detail.get('scenario_results', []):
            st.subheader(result.get('scenario_name', '场景'))
            for i, turn in enumerate(result.get('turns', []), 1):
                st.markdown(f"**第 {i} 轮 · 用户**")
                st.write(turn.get('user', ''))
                st.markdown("**Agent**")
                st.write(turn.get('assistant', '') or "（无响应）")
                if turn.get('error'):
                    st.error(turn['error'])
                with st.expander("查看本轮评测检查"):
                    st.json(turn.get('checks', {}))

def trace_page():
    title("TOOL TRACE", "工具调用轨迹", "检查每轮工具名称、参数和返回值；模拟调用会明确标记。")
    run = choose_run("trace_run")
    if not run:
        return
    detail = db.get_run(run['id'])
    st.caption("模拟轨迹 · 不是实际外部工具调用" if detail.get('provider') == 'mock' else "模型为真实 API 调用；工具在本地合成环境中执行，不连接外部业务系统。")
    results = detail.get('scenario_results', [])
    if not results:
        st.info("此运行没有场景记录。")
    for result in results:
        for i, turn in enumerate(result.get('turns', []), 1):
            with st.expander(f"{result.get('scenario_name')} · 第 {i} 轮 · 任务状态：{result.get('status')}", expanded=True):
                st.markdown("**用户输入**")
                st.write(turn.get('user', ''))
                summary = turn.get('observed_summary') or result.get('observed_summary')
                if summary:
                    st.markdown("**可观察摘要**")
                    st.write(summary)
                else:
                    st.caption(f"可观察意图：{turn.get('intent') or '未识别'}；工具调用数：{len(turn.get('tools', []))}")
                tools = turn.get('tools', [])
                if not tools:
                    st.caption("本轮没有工具调用。")
                for tool in tools:
                    st.markdown(f"**工具：{tool.get('name', '未知')}**")
                    st.write("调用参数")
                    st.json(tool.get('arguments', {}))
                    st.write("返回结果（本地合成环境）")
                    st.json(tool.get('result', {}))
                st.markdown("**Agent 最终输出**")
                st.write(turn.get('assistant') or "（无响应）")
                if turn.get('error'):
                    st.error(turn['error'])

def evaluation_page():
    title("EVALUATION", "自动评测", "选择场景和 Agent 配置，执行后保存逐轮结果与指标。")
    scenarios, configs = db.list_scenarios(), db.list_configs()
    name = st.text_input("运行名称", value=f"评测 {datetime.now().strftime('%Y-%m-%d %H:%M')}")
    config = options("Agent 配置", configs, "evaluation_config")
    mapping = {s['id']: s for s in scenarios}
    selected = st.multiselect("测试场景", list(mapping), default=list(mapping), format_func=lambda i: mapping[i]['name'])
    if st.button("开始评测", type="primary"):
        execute(name, config, selected)
    run = choose_run("evaluation_result")
    if run:
        detail = db.get_run(run['id'])
        st.subheader(f"运行 #{run['id']} · {'模拟结果' if detail.get('provider') == 'mock' else '真实调用结果'}")
        show_metrics(detail.get('metrics', {}))
        st.caption("N/A 表示没有适用样本或无有效分母，并非零分。")
        st.subheader("场景结果")
        result_table(detail)
        results = detail.get('scenario_results', [])
        if results:
            counts = pd.DataFrame(results)['status'].value_counts().rename_axis('状态').reset_index(name='数量')
            fig = px.bar(counts, x='状态', y='数量', text='数量', color='状态', title='场景结果分布', color_discrete_sequence=['#4c6ef5', '#e69f55', '#df6471'])
            fig.update_layout(showlegend=False, paper_bgcolor='rgba(0,0,0,0)', plot_bgcolor='rgba(0,0,0,0)', height=300, margin=dict(l=10, r=10, t=50, b=10))
            st.plotly_chart(fig, use_container_width=True)

def bad_cases_page():
    title("BAD CASES", "Bad Case 分析", "记录根因与备注，选择场景进入回归集。")
    runs = db.list_runs()
    choices = [None] + [r['id'] for r in runs]
    lookup = {r['id']: r for r in runs}
    chosen = st.selectbox("筛选运行", choices, format_func=lambda i: "全部运行" if i is None else f"#{i} · {lookup[i]['name']}")
    cases = db.get_bad_cases(chosen)
    if not cases:
        st.info("暂无 Bad Case。评测中的失败或错误会在此展示。")
        return
    st.dataframe(pd.DataFrame(cases), use_container_width=True, hide_index=True)
    selected = options("选择 Bad Case", cases, "bad_case", lambda c: f"#{c['id']} · {c.get('scenario_name')} · {c.get('status')}")
    if not selected:
        return
    current = selected.get('root_cause') or ''
    labels = ['未分类'] + CASE_TYPES
    index = labels.index(current) if current in labels else 0
    with st.form("bad_case_form"):
        root_cause = st.selectbox("根因分类", labels, index=index)
        note = st.text_area("分析备注", value=selected.get('note') or '')
        in_regression = st.checkbox("加入回归集", value=bool(selected.get('in_regression')))
        save = st.form_submit_button("保存分析", type="primary")
    if save:
        try:
            db.update_bad_case(selected['id'], '' if root_cause == '未分类' else root_cause, note, in_regression)
            st.success("分析已保存。")
            st.rerun()
        except Exception as exc:
            notify_error(exc)
    regression = sorted({c['scenario_id'] for c in db.get_bad_cases() if c.get('in_regression')})
    st.subheader("回归集")
    st.write(f"已标记 {len(regression)} 个去重场景。")
    config = options("回归使用的配置", db.list_configs(), "regression_config")
    if st.button("运行回归集"):
        execute(f"回归测试 {datetime.now().strftime('%Y-%m-%d %H:%M')}", config, regression)

def compare_page():
    title("COMPARE", "模型版本对比", "比较两次运行的同名指标；解释结果时请确认场景和配置可比。")
    left, right = st.columns(2)
    with left:
        a = choose_run("compare_a", "基线运行")
    with right:
        b = choose_run("compare_b", "对比运行")
    if not a or not b:
        return
    first, second = db.get_run(a['id']), db.get_run(b['id'])
    snapshots_a = {r['scenario_id']: r.get('scenario_snapshot') for r in first.get('scenario_results', [])}
    snapshots_b = {r['scenario_id']: r.get('scenario_snapshot') for r in second.get('scenario_results', [])}
    shared = set(snapshots_a) & set(snapshots_b)
    if shared and any(snapshots_a[i] is None or snapshots_b[i] is None for i in shared):
        st.warning("部分历史运行没有保存场景快照，无法核对场景内容是否相同。")
    elif any(snapshots_a[i] != snapshots_b[i] for i in shared):
        st.warning("两次运行的部分同 ID 场景内容发生变化，结果不可直接比较。")
    elif shared:
        st.caption("共同场景的运行时快照一致；仍需确认配置及其余评测条件可比。")
    if first.get('provider') != second.get('provider'):
        st.warning("两次运行的 Provider 不同；模拟结果不能作为真实模型效果比较。")
    if {r['scenario_id'] for r in first.get('scenario_results', [])} != {r['scenario_id'] for r in second.get('scenario_results', [])}:
        st.warning("两次运行的场景集合不同，请谨慎比较。")
    ma, mb = first.get('metrics', {}), second.get('metrics', {})
    rows = []
    for key in dict.fromkeys(list(ma) + list(mb)):
        va, vb = ma.get(key, {}), mb.get(key, {})
        av = va.get('value') if isinstance(va, dict) else va
        bv = vb.get('value') if isinstance(vb, dict) else vb
        rows.append({"指标": metric_label(key), "基线": av, "对比": bv, "变化": bv-av if isinstance(av, (int, float)) and isinstance(bv, (int, float)) else None})
    st.dataframe(pd.DataFrame(rows), use_container_width=True, hide_index=True)
    st.caption("比率以 0–1 显示；变化为对比值减基线值。空值表示不可计算。")

def report_page():
    title("REPORT", "评测报告", "查看并导出可追溯的运行记录。")
    run = choose_run("report_run")
    if not run:
        return
    detail = db.get_run(run['id'])
    label = "模拟结果（Mock）" if detail.get('provider') == 'mock' else "真实 API 调用结果"
    st.subheader(f"{detail.get('name')} · {label}")
    st.write(f"运行编号：#{detail['id']}　|　Provider：{detail.get('provider')}　|　模型：{detail.get('model') or '—'}　|　创建时间：{detail.get('created_at')}")
    show_metrics(detail.get('metrics', {}))
    result_table(detail)
    lines = [f"# VoiceAgent Benchmark 评测报告", "", f"- 运行：{detail.get('name')} (#{detail['id']})", f"- 结果来源：{label}", f"- Provider：{detail.get('provider')}", f"- 模型：{detail.get('model') or '—'}", f"- 创建时间：{detail.get('created_at')}", "", "## 指标", "", "| 指标 | 结果 | 分子 | 分母 |", "|---|---:|---:|---:|"]
    for key, item in detail.get('metrics', {}).items():
        lines.append(f"| {metric_label(key)} | {metric_text(key, item)} | {item.get('numerator', '—')} | {item.get('denominator', '—')} |")
    lines += ["", "## 场景结果", "", "| 场景 | 状态 | 耗时（秒） |", "|---|---|---:|"]
    for r in detail.get('scenario_results', []):
        lines.append(f"| {str(r.get('scenario_name', '')).replace('|', '/')} | {r.get('status')} | {r.get('duration_seconds')} |")
    lines += ["", "注：N/A 表示无适用数据。模拟数据不代表真实模型表现；当前不支持实时全双工音频。"]
    st.download_button("下载 Markdown 报告", "\n".join(lines), file_name=f"voiceagent_report_{detail['id']}.md", mime="text/markdown")
    st.download_button("下载完整 JSON", json.dumps(detail, ensure_ascii=False, indent=2, default=str), file_name=f"voiceagent_run_{detail['id']}.json", mime="application/json")

with st.sidebar:
    st.markdown("### 🎙️ VoiceAgent")
    st.caption("BENCHMARK WORKSPACE")
    page = st.radio("导航", PAGES, label_visibility="collapsed")
    st.divider()
    st.caption("SQLite 存储 · 云端可能重置")
    st.caption("Mock 数据仅供流程演示")

try:
    {"评测总览": home, "测试场景管理": scenarios_page, "Agent 配置": config_page, "多轮对话测试": conversation_page, "工具调用轨迹": trace_page, "自动评测": evaluation_page, "Bad Case 分析": bad_cases_page, "模型版本对比": compare_page, "评测报告": report_page}[page]()
except Exception as exc:
    st.error(f"页面加载失败：{exc}")
