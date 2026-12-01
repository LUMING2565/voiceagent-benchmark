# VoiceAgent Benchmark

一个面向中文订单服务场景的语音 Agent 评测工作台 MVP。使用结构化多轮**文本**场景检查意图、工具调用与回复，通过本地 SQLite 保存场景、配置、运行结果和 Bad Case。提供脚本回放 Mock 和兼容 OpenAI Chat Completions 的真实模型调用。

> 本项目所有内置场景、订单和 Mock 输出均为人工合成示例，不含真实客户或公司内部数据。Mock 为预先编写的脚本回放，完美通过只说明脚本匹配预期，不能证明模型能力。即使使用真实模型，工具与订单仍在本地合成环境中执行。当前没有真实音频采集、ASR、TTS、实时打断或全双工能力，相关场景仅以文本事件模拟。

## 环境与启动（Windows PowerShell）

需要 Python 3.10 或更高版本、pip。首次运行，在项目根目录执行：

```powershell
py -3 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m streamlit run app.py
```

按终端显示的本地地址在浏览器中打开。若系统没有 `py` 启动器，可将上述 `py -3` 换为可用的 Python 路径。结束时在运行终端按 `Ctrl+C`。运行测试：

```powershell
.\.venv\Scripts\python.exe -m pytest -q
```

首次启动会创建 `data/voice_benchmark.db` 并导入十条合成场景；后续刷新保留数据，不会反复导入。可通过环境变量 `VOICE_BENCHMARK_DB` 指定数据库路径。数据库和密钥默认被 `.gitignore` 忽略，提交代码前仍应自行检查暂存文件。

## 快速演示

1. 首页点击「一键运行 Mock 演示」，即可运行当前场景并查看结果，无需 API Key。
2. 如需选择场景，在侧边栏「Agent 配置」保存默认的 `Demo Mock`，再打开「自动评测」选择配置与场景并点击「开始评测」。每次运行均保存逐轮响应、工具调用、规则检查与聚合指标。
3. 在「多轮对话测试」查看预设轮次及逐轮结果，在「工具调用轨迹」查看工具参数、合成返回值和可观察摘要。
4. 失败或出错的场景会进入「Bad Case 分析」；可填写根因与备注、标记回归集并重新运行。
5. 在「模型版本对比」选择两次运行；在「评测报告」下载 Markdown 摘要或完整 JSON。

「测试场景管理」支持新建、编辑、删除和导入 JSON。`examples/scenarios.json` 是与内置数据对应的可导入合成示例；首次启动时已有同样的场景，重复导入会新增记录。内置十类分别覆盖订单查询、取消、金额确认、信息补充、改变主意、模拟打断、工具失败、模糊表达、多意图与上下文记忆。模拟打断不是实时音频测试。

## 真实模型接入

1. 在可信的本地或私密环境，将 `.env.example` 复制为 `.env`：`Copy-Item .env.example .env`，显式设置 `VOICE_BENCHMARK_PUBLIC_DEMO=false` 后填入自己的 `OPENAI_API_KEY`，按需设置 `OPENAI_BASE_URL`（服务的 `/v1` 根地址）和 `OPENAI_MODEL`。也可以设置同名环境变量；切勿提交 `.env` 或把密钥粘贴在场景、配置、报告里。
2. 在「Agent 配置」新建 `openai` Provider；模型名称和 Base URL 可留空以使用环境变量，也可在页面覆盖。使用可信的 HTTPS 兼容服务；所选模型服务需支持 Chat Completions、工具调用与遵循 JSON 格式输出。
3. 在「自动评测」选择该配置。程序实际向 `{base_url}/chat/completions` 发请求；工具调用只在本地的合成订单数据上执行。真实请求可能收费，网络、认证、模型格式等错误会显示为错误，不会伪造成成功结果。

默认公开演示模式（未配置或设置 `VOICE_BENCHMARK_PUBLIC_DEMO=true`）仅允许 Mock，后端会阻止真实 Provider 调用。环境变量或 Streamlit Secrets 任一来源设置为 true 时均启用公开演示模式；如需调用真实 API，两处均不能为 true，并且至少一处须显式设置为 false。无效开关值会报错。API 密钥只从环境变量或 Streamlit Secrets 读取，不存入 SQLite；场景文本会发送给所配置的模型服务，请只使用有权发送的数据。更换 `.env` 或数据库路径后重启 Streamlit 进程。

## Streamlit Community Cloud 部署

本仓库已准备 Cloud 部署文件；部署后由平台生成实际地址，本项目没有预设或伪造在线链接。

1. 将本项目推送到自己的 GitHub 仓库，确认不包含 `.env`、`.streamlit/secrets.toml`、数据库及任何敏感信息。`requirements.txt` 位于仓库根目录。
2. 登录 [Streamlit Community Cloud](https://share.streamlit.io/)，创建应用，选择仓库与分支，入口文件填写 `app.py`。在高级设置中选择 Python 3.11 或 3.12，然后部署。部署界面的可用选项可能随平台更新。
3. 公开作品集保持默认 Mock-only 模式，不配置任何真实 API Key；部署成功后在首页点击「一键运行 Mock 演示」，即可运行预设场景。具体操作见 [Streamlit 官方部署说明](https://docs.streamlit.io/deploy/streamlit-community-cloud/deploy-your-app/deploy)。

**公开访问的数据与密钥边界：**此 MVP 没有登录、访问控制、用户隔离或请求限额。连接同一部署实例的访客共享本地 SQLite，能够查看、增改和删除场景、配置及运行记录；不要上传私人、敏感或真实客户数据。默认公开演示模式在后端禁止真实 Provider；部署时可在 Secrets 显式设置 `VOICE_BENCHMARK_PUBLIC_DEMO = true`，且不要配置真实密钥。如果关闭该模式，访客可设置任意模型 Base URL，可能将共享密钥发送到自己控制的地址并触发付费调用。如需公开真实模型调用，须先实现鉴权、可信服务地址限制及限额，再单独评估部署安全。

**云端保存限制：**[Streamlit 官方说明](https://docs.streamlit.io/develop/concepts/connections/connecting-to-data)指出 Community Cloud 不保证本地文件持久化；重启或平台变更后 SQLite 数据可能丢失。当前应用仅支持 SQLite 文件，设置 `VOICE_BENCHMARK_DB` 只是更改文件路径，并不接入托管数据库；如需可靠持久化、备份和多人隔离，须另行开发受控的持久数据库方案。报告页提供 Markdown 和 JSON 下载，适合手动保留单次运行结果，不等同完整数据库备份。

**受控环境下的 Secrets：**仅在访问者和自定义 Base URL 均受可信控制时，才可在应用设置的 Secrets 粘贴根级 TOML 变量、显式将 `VOICE_BENCHMARK_PUBLIC_DEMO` 设置为 `false` 并填写真实值，格式参考 `.streamlit/secrets.toml.example`；确保环境变量未将该项设为 true。Streamlit 将根级 Secrets 映射为环境变量供当前 Provider 使用；参见[官方 Secrets 文档](https://docs.streamlit.io/develop/concepts/connections/secrets-management)。不要将真实 `secrets.toml` 提交到仓库。默认 Mock 不需要任何 Secrets。

## 指标口径

均基于场景标注和可观察结果的确定性规则，不能替代人工评审。每个指标显示分子和分母，分母为零显示 N/A。API 请求或响应错误的场景标为 `error`，从所有指标分母剔除；请同时关注错误数，避免只看成功率。

| 指标 | 实际定义 |
| --- | --- |
| Task Success Rate | 所有适用逐轮检查均通过的有效场景数 / 有效场景数。 |
| Intent Accuracy | 意图字符串精确相等的有效轮次数 / 有效轮次数。 |
| Tool Selection Accuracy | 工具名及调用顺序与期望完全相等的有效轮次数 / 有效轮次数；无工具期望时要求无调用。 |
| Argument Accuracy | 带预期参数的适用轮次中，调用工具的预期键值匹配的比例；多次调用按顺序检查。 |
| Context Retention | 标注了上下文参数的轮次中，调用参数包含预期上下文键值的比例。 |
| Failure Recovery Rate | 标注恢复的轮次中，工具确实失败且回复包含预期关键词的比例。 |
| Average Tool Calls | 有效场景的工具调用总数 / 有效场景数。 |
| Task Completion Time | 有效场景实际执行墙钟耗时之和 / 有效场景数，含请求及本地处理，并非音频延迟或用户真实体验。 |

回复关键词匹配是简单的包含检查；非恢复场景还要求工具成功。指标受场景标注、规则和测试集覆盖影响。对比版本时应使用相同的场景集、配置和口径。每次新运行保存当时的场景及规则快照；对比页面会提示共同场景内容发生变化，旧运行若没有快照则提示无法核对。模拟结果不能作为真实模型效果对比。

## 结构与数据

```text
app.py                       Streamlit 页面
voice_benchmark/backend.py   持久化、执行与规则指标
voice_benchmark/providers.py Mock 回放、真实 API 与合成工具
voice_benchmark/schemas.py   Pydantic 数据校验
voice_benchmark/scenarios.py 内置合成场景
examples/scenarios.json      可导入的合成场景数据
tests/                       核心业务单元测试
data/voice_benchmark.db      首次运行生成，本地数据
```

场景为 JSON 对象，包括 `name`、`category`、`description`、`turns`；每轮包含 `user`、`expected_intent` 及可选的工具、参数、回复关键词、上下文与恢复预期。`mock` 字段只用于模拟回放。Agent 配置保存名称、Provider、模型和 Base URL；运行保存来源、场景结果、执行时的场景快照、逐轮检查、工具轨迹和指标；Bad Case 保存关联运行和场景、根因、备注及回归标记。场景导入与编辑使用 Pydantic 校验，界面会反馈错误。

## 截图生成

在本地启动应用并完成一次 Mock 评测，打开「评测总览」「自动评测」和「工具调用轨迹」页面，用 Windows `Win + Shift + S` 截屏。若将截图加入 GitHub，请仅使用本项目合成示例，检查页面中无密钥和敏感数据。

## 当前范围

当前不支持真实音频上传和识别、TTS、语音延迟／全双工／打断性能测试、外部业务工具连接、人工打分、语义裁判或多用户权限；场景快照随运行保存，但不提供独立的场景版本管理。模拟工具和规则主要覆盖订单场景；扩展其他业务需增加工具、标注及相应测试。
