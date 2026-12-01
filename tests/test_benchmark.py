import json
import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from voice_benchmark import backend
from voice_benchmark.providers import OpenAIProvider
from voice_benchmark import settings


@pytest.fixture
def db(tmp_path, monkeypatch):
    engine = create_engine(f"sqlite:///{(tmp_path / 'test.db').as_posix()}")
    monkeypatch.setattr(backend, "engine", engine)
    monkeypatch.setattr(backend, "Session", sessionmaker(bind=engine, expire_on_commit=False))
    backend.init_db()
    yield
    engine.dispose()


def test_mock_run_and_multi_intent(db):
    run_id = backend.run_benchmark("demo")
    run = backend.get_run(run_id)
    assert run['provider'] == 'mock'
    assert run['model'] == 'scripted-demo'
    assert len(run['scenario_results']) == 10
    assert run['metrics']['Task Success Rate'] == {'value': 1.0, 'numerator': 10, 'denominator': 10}
    multi = next(row for row in run['scenario_results'] if row['scenario_name'] == '多意图')
    assert len(multi['turns']) == 1
    assert multi['scenario_snapshot']['name'] == '多意图'
    assert [call['name'] for call in multi['turns'][0]['tools']] == ['query_order', 'cancel_order']
    assert multi['turns'][0]['checks']['arguments'] is True


def test_rule_denominators_and_errors_are_not_model_failures():
    step = {'expected_intent': 'clarify', 'expected_tool': None, 'expected_args': {}, 'expected_response_contains': []}
    output = {'intent': 'clarify', 'assistant': '请提供订单号', 'tools': []}
    check = backend.evaluate_turn(step, output)
    assert check['tool'] is True and check['arguments'] is None and check['recovery'] is None
    failed = backend.evaluate_turn(step, output, 'network failed')
    assert all(value is None for value in failed.values())
    metrics = backend.compute_metrics([{'status': 'error', 'duration_seconds': 2.0, 'turns': [{'checks': failed, 'tools': []}]}])
    assert all(m['value'] is None and m['denominator'] == 0 for m in metrics.values())


def test_validation_persistence_and_bad_case(db):
    scenario = backend.list_scenarios()[0]
    scenario.pop('id')
    scenario['name'] = '测试场景'
    scenario['turns'][0]['mock']['response'] = '错误演示回答'
    sid = backend.save_scenario(scenario)
    run_id = backend.run_benchmark('bad case', scenario_ids=[sid])
    cases = backend.get_bad_cases(run_id)
    assert len(cases) == 1 and cases[0]['status'] == 'failed'
    backend.update_bad_case(cases[0]['id'], '示例归因', '复测', True)
    assert backend.get_bad_cases(run_id)[0]['in_regression'] is True
    backend.init_db()
    assert len(backend.list_scenarios()) == 11
    with pytest.raises(ValueError):
        backend.save_scenario({'name': '', 'turns': []})
    scenario['turns'][0]['expected_calls'] = [{'arguments': {}}]
    with pytest.raises(ValueError):
        backend.save_scenario(scenario)
    scenario['turns'][0]['expected_calls'] = []
    scenario['turns'][0]['mock']['calls'] = [{'name': 'query_order', 'arguments': 'not an object'}]
    with pytest.raises(ValueError):
        backend.save_scenario(scenario)


def test_real_provider_uses_actual_http_and_local_tool(monkeypatch):
    monkeypatch.setenv('OPENAI_API_KEY', 'test-key')
    monkeypatch.setenv('VOICE_BENCHMARK_PUBLIC_DEMO', 'false')
    monkeypatch.setattr(settings, '_streamlit_setting', lambda name: None)
    observed = []
    class Response:
        ok = True
        def __init__(self, message): self.message = message
        def json(self): return {'choices': [{'message': self.message}]}
    messages = iter([
        {'role': 'assistant', 'content': None, 'tool_calls': [{'id': '1', 'type': 'function', 'function': {'name': 'query_order', 'arguments': '{"order_id":"A100"}'}}]},
        {'role': 'assistant', 'content': json.dumps({'intent': 'query_order', 'response': '待发货'})},
    ])
    def fake_post(url, **kwargs):
        observed.append((url, kwargs))
        return Response(next(messages))
    monkeypatch.setattr('voice_benchmark.providers.requests.post', fake_post)
    provider = OpenAIProvider('test-model', 'https://example.test/v1')
    result = provider.respond({'user': '查订单'}, [], {'A100': {'status': '待发货', 'amount': 128}})
    assert len(observed) == 2
    assert observed[0][0] == 'https://example.test/v1/chat/completions'
    assert result['tools'][0]['result']['status'] == '待发货'
    assert result['assistant'] == '待发货'


def test_partial_tool_trace_survives_api_error(monkeypatch):
    from voice_benchmark.providers import ProviderError
    monkeypatch.setenv('OPENAI_API_KEY', 'test-key')
    monkeypatch.setenv('VOICE_BENCHMARK_PUBLIC_DEMO', 'false')
    monkeypatch.setattr(settings, '_streamlit_setting', lambda name: None)
    class Response:
        ok = True
        def json(self):
            return {'choices': [{'message': {'role': 'assistant', 'content': None, 'tool_calls': [
                {'id': '1', 'type': 'function', 'function': {'name': 'query_order', 'arguments': '{"order_id":"A100"}'}}]}}]}
    counter = []
    def fake_post(*args, **kwargs):
        counter.append(1)
        if len(counter) > 1:
            import requests
            raise requests.Timeout('connection error')
        return Response()
    monkeypatch.setattr('voice_benchmark.providers.requests.post', fake_post)
    with pytest.raises(ProviderError) as exc:
        OpenAIProvider('test-model', 'https://example.test/v1').respond(
            {'user': '查订单'}, [], {'A100': {'status': '待发货', 'amount': 128}})
    assert len(exc.value.calls) == 1
    assert exc.value.calls[0]['result']['ok'] is True


def test_default_mock_config_is_created_once(db):
    configs = backend.list_configs()
    assert len(configs) == 1
    assert configs[0]['name'] == 'Demo Mock' and configs[0]['provider'] == 'mock'
    assert backend.get_run(backend.run_benchmark('first run', config_id=configs[0]['id']))['provider'] == 'mock'
    backend.delete_config(configs[0]['id'])
    backend.init_db()
    assert backend.list_configs() == []


def test_public_demo_blocks_real_requests_server_side(db, monkeypatch):
    monkeypatch.setenv('VOICE_BENCHMARK_PUBLIC_DEMO', 'true')
    monkeypatch.setenv('OPENAI_API_KEY', 'server-secret-never-send')
    monkeypatch.setattr(settings, '_streamlit_setting', lambda name: None)
    def never_post(*args, **kwargs):
        pytest.fail('public demo must not send an HTTP request')
    monkeypatch.setattr('voice_benchmark.providers.requests.post', never_post)
    config_id = backend.save_config({'name': 'attempt', 'provider': 'openai', 'model': 'x', 'base_url': 'https://example.test'})
    with pytest.raises(ValueError, match='公开演示模式'):
        backend.run_benchmark('test', config_id=config_id)
    with pytest.raises(ValueError, match='公开演示模式'):
        OpenAIProvider('x', 'https://example.test')
    assert backend.list_runs() == []


def test_streamlit_secrets_and_env_precedence(monkeypatch):
    values = {'OPENAI_API_KEY': 'secret-from-streamlit', 'OPENAI_MODEL': 'demo-model',
              'VOICE_BENCHMARK_PUBLIC_DEMO': True}
    monkeypatch.setattr(settings, '_streamlit_setting', values.get)
    monkeypatch.delenv('OPENAI_API_KEY', raising=False)
    monkeypatch.setenv('VOICE_BENCHMARK_PUBLIC_DEMO', 'false')
    assert settings.setting('OPENAI_API_KEY') == 'secret-from-streamlit'
    assert settings.is_public_demo() is True
    monkeypatch.setenv('OPENAI_API_KEY', 'secret-from-env')
    assert settings.setting('OPENAI_API_KEY') == 'secret-from-env'
    values['VOICE_BENCHMARK_PUBLIC_DEMO'] = False
    provider = OpenAIProvider('', '')
    assert provider.api_key == 'secret-from-env' and provider.model == 'demo-model'
    monkeypatch.setenv('VOICE_BENCHMARK_PUBLIC_DEMO', 'invalid')
    with pytest.raises(ValueError, match='true 或 false'):
        settings.is_public_demo()


def test_public_mode_is_on_when_setting_is_missing(db, monkeypatch):
    monkeypatch.delenv('VOICE_BENCHMARK_PUBLIC_DEMO', raising=False)
    monkeypatch.setattr(settings, '_streamlit_setting', lambda name: None)
    assert settings.is_public_demo() is True
    with pytest.raises(ValueError, match='公开演示模式'):
        backend.run_benchmark('test', provider='openai')


def test_database_path_is_stable_and_configurable(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, '_streamlit_setting', lambda name: None)
    monkeypatch.chdir(tmp_path)
    monkeypatch.delenv('VOICE_BENCHMARK_DB', raising=False)
    assert settings.database_path() == settings.PROJECT_ROOT / 'data' / 'voice_benchmark.db'
    monkeypatch.setenv('VOICE_BENCHMARK_DB', 'custom/bench.db')
    assert settings.database_path() == settings.PROJECT_ROOT / 'custom' / 'bench.db'
    monkeypatch.setenv('VOICE_BENCHMARK_DB', str(tmp_path / 'mounted' / 'db.sqlite'))
    assert settings.database_path() == tmp_path / 'mounted' / 'db.sqlite'
