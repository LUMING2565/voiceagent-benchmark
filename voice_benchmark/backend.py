"""Persistent benchmark service. All result metrics are deterministic rule checks."""
import json
from threading import RLock
from time import perf_counter
from datetime import datetime, timezone

from sqlalchemy import create_engine, Column, Integer, String, Text, Boolean, select, text
from sqlalchemy.orm import declarative_base, sessionmaker

from .schemas import Scenario, Config
from .scenarios import DEMO_SCENARIOS
from .providers import MockProvider, OpenAIProvider
from .settings import database_path, is_public_demo

DB_PATH = database_path()
DB_PATH.parent.mkdir(parents=True, exist_ok=True)
engine = create_engine(f"sqlite:///{DB_PATH.as_posix()}", connect_args={"check_same_thread": False})
Session = sessionmaker(bind=engine, expire_on_commit=False)
Base = declarative_base()
_INIT_LOCK = RLock()


class ScenarioRecord(Base):
    __tablename__ = "scenarios"
    id = Column(Integer, primary_key=True)
    data = Column(Text, nullable=False)


class ConfigRecord(Base):
    __tablename__ = "configs"
    id = Column(Integer, primary_key=True)
    data = Column(Text, nullable=False)


class RunRecord(Base):
    __tablename__ = "runs"
    id = Column(Integer, primary_key=True)
    data = Column(Text, nullable=False)


class BadCaseRecord(Base):
    __tablename__ = "bad_cases"
    id = Column(Integer, primary_key=True)
    run_id = Column(Integer, nullable=False)
    scenario_id = Column(Integer, nullable=False)
    scenario_name = Column(String, nullable=False)
    status = Column(String, nullable=False)
    root_cause = Column(String, default="")
    note = Column(Text, default="")
    in_regression = Column(Boolean, default=False)


def dumps(value):
    return json.dumps(value, ensure_ascii=False)


def init_db():
    with _INIT_LOCK:
        Base.metadata.create_all(engine)
        with Session.begin() as session:
            # Atomic markers prevent duplicate inserts when two browser sessions start together.
            session.execute(text("CREATE TABLE IF NOT EXISTS app_meta (key TEXT PRIMARY KEY, value TEXT NOT NULL)"))
            marker = session.execute(text("INSERT OR IGNORE INTO app_meta (key, value) VALUES ('seeded', '1')"))
            if marker.rowcount:
                for data in DEMO_SCENARIOS:
                    session.add(ScenarioRecord(data=dumps(Scenario.model_validate(data).model_dump(exclude={"id"}))))
            config_marker = session.execute(text("INSERT OR IGNORE INTO app_meta (key, value) VALUES ('default_config_seeded', '1')"))
            if config_marker.rowcount and not session.scalar(select(ConfigRecord.id).limit(1)):
                config = Config(name="Demo Mock", provider="mock", model="", base_url="")
                session.add(ConfigRecord(data=dumps(config.model_dump(exclude={"id"}))))


def _list(cls):
    with Session() as session:
        return [{**json.loads(row.data), "id": row.id} for row in session.scalars(select(cls).order_by(cls.id)).all()]


def _save(cls, schema, data):
    parsed = schema.model_validate(data)
    identifier = parsed.id
    with Session.begin() as session:
        record = session.get(cls, identifier) if identifier else None
        if identifier and not record:
            raise ValueError("记录不存在。")
        if not record:
            record = cls()
            session.add(record)
        record.data = dumps(parsed.model_dump(exclude={"id"}))
        session.flush()
        return record.id


def _delete(cls, identifier):
    with Session.begin() as session:
        record = session.get(cls, identifier)
        if not record:
            raise ValueError("记录不存在。")
        session.delete(record)


def list_scenarios(): return _list(ScenarioRecord)
def save_scenario(data): return _save(ScenarioRecord, Scenario, data)
def delete_scenario(identifier): return _delete(ScenarioRecord, identifier)
def list_configs(): return _list(ConfigRecord)
def save_config(data): return _save(ConfigRecord, Config, data)
def delete_config(identifier): return _delete(ConfigRecord, identifier)
def list_runs(): return _list(RunRecord)


def get_run(identifier):
    with Session() as session:
        row = session.get(RunRecord, identifier)
        if not row:
            raise ValueError("运行记录不存在。")
        return {**json.loads(row.data), "id": row.id}


def _contains_args(expected, tools, expected_tool=None):
    return any((not expected_tool or call['name'] == expected_tool) and
               all(call['arguments'].get(k) == v for k, v in expected.items()) for call in tools)


def evaluate_turn(step, output, error=""):
    tools = output.get("tools", [])
    expected_tool = step.get("expected_tool")
    expected_args = step.get("expected_args", {})
    expected_calls = step.get("expected_calls", [])
    context = step.get("context_args", {})
    phrases = step.get("expected_response_contains", [])
    response_ok = all(p.casefold() in output.get("assistant", "").casefold() for p in phrases)
    if error:
        # An unavailable response cannot establish whether the agent passed or failed.
        return {key: None for key in ("intent", "tool", "arguments", "response", "context", "recovery", "tool_result")}
    checks = {
        "intent": not error and output.get("intent") == step.get("expected_intent"),
        "tool": not error and ([c['name'] for c in tools] == ([c['name'] for c in expected_calls] if expected_calls else ([expected_tool] if expected_tool else []))),
        "arguments": (not error and len(tools) == len(expected_calls) and all(actual['name'] == expected['name'] and all(actual['arguments'].get(k) == v for k, v in expected.get('arguments', {}).items()) for actual, expected in zip(tools, expected_calls))) if expected_calls else ((not error and _contains_args(expected_args, tools, expected_tool)) if expected_args else None),
        "response": (not error and response_ok) if phrases else None,
        "context": (not error and _contains_args(context, tools, expected_tool)) if context else None,
        "recovery": (not error and any(not c.get('result', {}).get('ok', False) for c in tools) and response_ok) if step.get('expected_recovery') else None,
        "tool_result": (all(c.get('result', {}).get('ok', False) for c in tools) if not step.get('expected_recovery') else None) if tools else None,
    }
    return checks


def _ratio(numerator, denominator):
    return {"value": numerator / denominator if denominator else None, "numerator": numerator, "denominator": denominator}


def compute_metrics(results):
    evaluated = [result for result in results if result['status'] != 'error']
    turns = [turn for result in evaluated for turn in result['turns']]
    metrics = {"Task Success Rate": _ratio(sum(x['status'] == 'success' for x in evaluated), len(evaluated))}
    for name, key in [("Intent Accuracy", "intent"), ("Tool Selection Accuracy", "tool"),
                      ("Argument Accuracy", "arguments"), ("Context Retention", "context"),
                      ("Failure Recovery Rate", "recovery")]:
        values = [turn['checks'][key] for turn in turns if turn['checks'][key] is not None]
        metrics[name] = _ratio(sum(values), len(values))
    metrics["Average Tool Calls"] = _ratio(sum(len(t['tools']) for t in turns), len(evaluated))
    metrics["Task Completion Time"] = _ratio(sum(x['duration_seconds'] for x in evaluated), len(evaluated))
    return metrics


def run_benchmark(name, provider='mock', model='', base_url='', scenario_ids=None, config_id=None):
    if not str(name).strip():
        raise ValueError("运行名称不能为空。")
    if config_id is not None:
        config = next((c for c in list_configs() if c['id'] == config_id), None)
        if config is None:
            raise ValueError("配置不存在。")
        provider, model, base_url = config['provider'], config['model'], config['base_url']
    if provider not in ('mock', 'openai'):
        raise ValueError("未知 provider。")
    if provider == 'openai' and is_public_demo():
        raise ValueError("公开演示模式仅支持 Mock，真实模型调用已在服务器端禁用。")
    agent = MockProvider() if provider == 'mock' else OpenAIProvider(model, base_url)
    selected = list_scenarios()
    if scenario_ids is not None:
        wanted = set(scenario_ids)
        selected = [x for x in selected if x['id'] in wanted]
        if len(selected) != len(wanted):
            raise ValueError("部分场景不存在。")
    if not selected:
        raise ValueError("请至少选择一个场景。")
    results = []
    for scenario in selected:
        started = perf_counter()
        history, rows = [], []
        orders = {"A100": {"status": "待发货", "amount": 128}}
        for step in scenario['turns']:
            error = ''
            try:
                output = agent.respond(step, history, orders)
            except Exception as exc:
                error = str(exc)
                output = {"intent": "", "assistant": "", "tools": getattr(exc, "calls", [])}
            checks = evaluate_turn(step, output, error)
            summary = f"意图：{output['intent'] or '未获得'}；工具：{', '.join(c['name'] for c in output['tools']) or '无'}；" + ("本轮出错" if error else "已返回回复")
            rows.append({"user": step['user'], **output, "checks": checks, "error": error, "observed_summary": summary})
            history.extend([{"role": "user", "content": step['user']}, {"role": "assistant", "content": output['assistant']}])
        all_checks = [v for row in rows for v in row['checks'].values() if v is not None]
        status = 'error' if any(row['error'] for row in rows) else ('success' if all(all_checks) else 'failed')
        results.append({"scenario_id": scenario['id'], "scenario_name": scenario['name'], "status": status,
                        "scenario_snapshot": scenario,
                        "duration_seconds": perf_counter() - started, "turns": rows})
    data = {"name": str(name).strip(), "provider": provider, "model": (agent.model if provider == 'openai' else 'scripted-demo'),
            "created_at": datetime.now(timezone.utc).isoformat(), "metrics": compute_metrics(results), "scenario_results": results}
    with Session.begin() as session:
        record = RunRecord(data=dumps(data))
        session.add(record)
        session.flush()
        for result in results:
            if result['status'] != 'success':
                session.add(BadCaseRecord(run_id=record.id, scenario_id=result['scenario_id'], scenario_name=result['scenario_name'], status=result['status']))
        return record.id


def get_bad_cases(run_id=None):
    with Session() as session:
        query = select(BadCaseRecord).order_by(BadCaseRecord.id)
        if run_id is not None:
            query = query.where(BadCaseRecord.run_id == run_id)
        return [{key: getattr(row, key) for key in ('id', 'run_id', 'scenario_id', 'scenario_name', 'status', 'root_cause', 'note', 'in_regression')} for row in session.scalars(query)]


def update_bad_case(case_id, root_cause='', note='', in_regression=False):
    if len(root_cause) > 500 or len(note) > 5000:
        raise ValueError("归因或备注过长。")
    with Session.begin() as session:
        case = session.get(BadCaseRecord, case_id)
        if not case:
            raise ValueError("Bad Case 不存在。")
        case.root_cause, case.note, case.in_regression = root_cause, note, bool(in_regression)


def compare_runs(run_a_id, run_b_id):
    a, b = get_run(run_a_id), get_run(run_b_id)
    return {name: {"a": metric['value'], "b": b['metrics'][name]['value'],
                   "delta": (b['metrics'][name]['value'] - metric['value']) if metric['value'] is not None and b['metrics'][name]['value'] is not None else None}
            for name, metric in a['metrics'].items()}
