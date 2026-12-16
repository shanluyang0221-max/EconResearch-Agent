# ERA · EconResearch Agent

**把经济学实证研究拆成可复核的七步流程。** 面向需要反复切换文献、数据表和统计软件的研究者，用 Codex Skill 组织任务，用 Python 保存进度、检查证据和执行估计。

[打开交互演示 ↗](https://shanluyang0221-max.github.io/EconResearch-Agent/) · [运行协议](references/protocol.md) · [命令示例](references/guide.md) · [MIT](LICENSE)

> **试试这个问题**　模拟中政策效应设为 +0.12，为什么这次只估出了 −0.209？打开演示第六步，拖动滑块观察区间。无需登录、安装 Stata 或提交数据。

[![模拟回归区间和七步研究流程](docs/preview.png)](https://shanluyang0221-max.github.io/EconResearch-Agent/)

## 为什么做这个工具

我在做经济学实证研究时，常常需要回到几周前的决定。为什么选这个对照组？原始表改过之后，昨天的回归还能不能引用？ERA 把这些决定和证据存到项目目录，让助手从上一次确认过的步骤继续。

| 环节 | 研究者与助手怎样分工 |
| --- | --- |
| 1 提出问题 | 从模糊想法、政策或现有数据库出发，定义观察单位与结果指标 |
| 2 查阅文献 | 记录来源与阅读层级，核对指定页的原文定位短语 |
| 3 质疑方案 | 比较竞争性解释与否决条件，由研究者确认研究方向 |
| 4 获取数据 | 确认来源、字段及授权，核对主键、缺失与匹配损失 |
| 5 运行估计 | 确认模型后运行 OLS 或共同实施时点的平衡面板 DID，可选 Stata 复核 |
| 6 解释结果 | 报告区间、聚类数、样本变化及可检验的替代解释 |
| 7 恢复进度 | 保存事件和文件指纹，来源变更时提示复核 |

## 在本地跑一次

Python 3.11–3.13，推荐使用虚拟环境。在仓库根目录执行以下命令。模拟案例不需要 API 密钥、浏览器账号、Codex 或 Stata。

```bash
python -m venv .venv
# Windows PowerShell 使用 .\.venv\Scripts\Activate.ps1
# macOS / Linux 使用 source .venv/bin/activate
python -m pip install -r requirements.txt
python scripts/demo.py demo_run python
python -m unittest discover -s scripts -v
```

打开 `demo_run/runs/<运行编号>/报告.md`，并与同目录的 `estimate.json`、`sample.csv`、`spec.json` 对照。再次运行请换一个新目录。示例的文献、数据和确认均为模拟输入。终端脚本只回放预置决策，不调用大模型。

**作为 Codex Skill 使用**　将仓库克隆到本机 Codex 技能目录下的 `econ-research-assistant` 文件夹。在新对话尝试以下指令。

> 用 $econ-research-assistant 评估一个选题。企业获得流动性之后，会增加设备投入吗？先检索可核实的论文，给出竞争解释和放弃条件，等我确认问题再确定取数方案。

## 复核同一份样本

模拟固定种子为 42。60 家虚构企业，2016–2021 年，2019 年共同实施。模型包括企业和年份固定效应，按企业聚类。下表来自一次本地实跑。

| 引擎 | 企业年度观测 | DID 系数（百分点） | 聚类标准误 |
| --- | ---: | ---: | ---: |
| Python | 360 | −0.208826 | 0.247672 |
| Stata MP 18 | 360 | −0.208826 | 0.247672 |

95% 置信区间约为 [−0.7044, 0.2868]，同时包含零和模拟设定值。程序检查样本量、核心系数及标准误，不能排除两套估计共同使用了错误的变量定义。

已有授权 Stata 且本地兼容 MCP 服务提供 `stata_run_selection` 时，可另行执行以下命令。仅连接本机受信任的 `127.0.0.1:4000/mcp-streamable` 服务；软件和服务不随仓库分发。

```bash
python -m pip install -r requirements-optional.txt
python scripts/demo.py demo_both both
```

## 实现与边界

- [flow.py](scripts/flow.py) 将七步业务流程细分为十个可执行状态。研究方向、取数方案、主模型各需一次确认。确认由宿主转录，未做身份认证。适合单人串行使用。
- [sources.py](scripts/sources.py) 搜索本地文本 PDF，校验页码和定位短语。相关性、创新性及论文解读仍需研究者判断。
- [estimate.py](scripts/estimate.py) 和 [stata_bridge.py](scripts/stata_bridge.py) 处理估计及跨引擎核验。内置 DID 仅支持统一实施、平衡面板和至多 800 个单位。分期处理、IV、RDD 与大规模固定效应需另外设计。
- [browser_io.py](scripts/browser_io.py) 支持从已授权的 Playwright 页面接收直接下载。未集成数据库凭证，未验证各商业数据库的全自动下载。交互页只展示模拟运行和线性模型的区间平移。
- 默认研究档案保存在用户目录的 `Documents/ERA`，可设置 `ERA_HOME`。原始文献、运行记录、绝对路径和样本应留在个人环境，提交代码前检查暂存清单。
- [测试](scripts/test_flow.py) 覆盖跳步、缺少确认、来源失效、证据不符、异常面板与估计等情形。另有[基础脚本测试](scripts/test_era.py)。

## 作者分工

由经济学研究者提出真实业务需求，设计研究流程、人工确认规则和验收场景。AI 辅助编程、调试与测试。当前为个人研究原型，尚无独立用户效率评估。

**English** · A local-first research workflow for empirical economics. Review evidence, approve research decisions and reproduce a simulated difference-in-differences estimate in Python. Optional Stata verification via MCP. The browser walkthrough uses synthetic data only.
