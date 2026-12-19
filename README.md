# quiet-org · 静默组织

> 公司最贵的成本，是无效沟通；最隐蔽的浪费，是为了显得忙而做的管理。

`quiet-org` 是一套 **AI 优先的公司操作系统**。它不替人做决定，也不监控员工——它用四条硬规则和一份财务化的审计，把会议、汇报、「对齐」这类**沟通税**压下去，让工作回到「做出什么结果」。

- 没有决策的会 **开不了**
- 没有结果的活 **派不出去**
- 提案靠 **沉默通过**，不靠开会
- 例会 **不续就过期**
- 每个月告诉你：无效沟通烧掉了多少钱

## 四条规则

| 规则 | 机制 | 反的是什么 |
| --- | --- | --- |
| **会要有决策** | 请求会议必须写清「这次要决定什么」「必须产出什么」，否则创建失败 | 为了沟通而沟通的会 |
| **活要有结果** | 工作项必须有 outcome + 可验证的 metric；标题像「写周报/汇报/对齐」的必须挂到某个决策上 | 内卷式刷存在感、过程表演 |
| **沉默即通过** | 提案给 3–14 天期限，到期没人反对就自动通过并生成决策记录；有反对就升级给指定的人 | 等老板拍板、反复拉会 |
| **例会会过期** | 例行会议 28 天后自动失效，不再续就消失 | 僵尸例会、日历上的固定沟通税 |

附加一条：**每人同时最多 2 个进行中的工作项**（WIP limit），想接第三个先把前一个做完或砍掉。

## 快速开始

```bash
python3 -m pip install -e .
qo init

# 提案：到期没人反对就通过
qo propose "把每日站会换成摘要" --summary "每天异步读 digest，只有阻塞才开 15 分钟会" --days 3

# 开会要先交「决策 + 产出」
qo meeting request "每日站会" --decision "今天谁被阻塞" --artifact "阻塞清单" \
  --attendees alice,bob,carol --minutes 15 --recurring

# 工作要先写「结果 + 指标」；「写周报」这类不给挂决策就会被拒
qo work add "修复登录超时" --outcome "登录 P95 从 8s 到 2s" --metric "P95 < 2s" --owner alice --days 3

# 到期结算：沉默通过的提案自动变决策，过期的例会消失
qo decide

# 一份替代 30 分钟例会的摘要
qo digest

# 沟通成本与浪费审计（时薪 300）
qo audit --hourly 300 --days 30
```

先量出**导入前**的成本也可以——直接给 `audit` 一个日历导出：

```bash
qo audit --ics calendar.ics --hourly 300 --days 30
```

```
日历基线审计（最近 30 天，时薪 300）
  来源              calendar.ics
  会议数            4（另有 1 个全天事件未计）
  参会人时          7.25 小时
  会议成本          2175
  例行会议          1 个，成本 225
  汇报/同步类会议   3 个，可被 digest 替代 975
```

这就是「先有基线，再谈节省」：用 `.ics` 里的真实会议算出当前的沟通税，之后每次审计都有了对照。全天事件和窗口外的事件不计。

`qo audit` 输出示例：

```
沟通审计（最近 30 天，时薪 300）
  会议数            12
  会议成本          5400
  无产出会议        3 个，浪费 1350
  汇报/同步类会议   5 个，可被 digest 替代 2250
  已过期例行会议    2 个（固定成本 300/次）
  浪费合计          3600（占会议成本 66.7%）
  决策              9 条，其中 7 条靠沉默通过
  待人类裁决的提案  1
  进行中工作        6，已过期 1
```

## 战略规划：能被证伪的目标

战略不是 PPT，是**有假设、有指标、有复盘日期的目标**；到期必须有人做一次「继续 / 达成 / 放弃」的决定，决定同样写进决策记录。

```bash
qo objective add "把沟通成本降下来" \
  --hypothesis "把例会换成异步 digest，工程师每周多出 4 小时" \
  --metric "会议成本/月 降 40%" --owner ceo --weeks 12

qo work add "搭 digest 流水线" --outcome "每天 9 点自动发出摘要" \
  --metric "连续 5 个工作日按时发出" --owner alice --days 3 \
  --objective o-xxxxxx

qo strategy                       # 目标 → 挂在上面的工作 → 没挂目标的野活
qo objective review o-xxxxxx --outcome continue --note "数据在涨，再给 4 周" --owner ceo --weeks 4
```

规则：

- 没有 `--hypothesis` / `--metric` / `--owner` 的目标建不出来；复盘周期最长 26 周，到期不续就提醒。
- 目标可以有上下级（`--parent o-xxx`）：公司目标 → 部门目标 → 项目目标，最多三层；父目标是 `achieved`/`abandoned` 后不能再往下挂；`qo strategy` 和 `qo digest` 按缩进打印这棵树。
- `objective review` 的 `continue / achieved / abandoned` 都会生成一条决策记录，**「我们决定继续做」也要留痕**。
- 工作项可以（也应该）用 `--objective` 挂到一个目标上；`qo strategy`、`qo digest`、`qo audit` 都会把**没挂目标的工作**单独拎出来——要么挂个目标，要么砍掉。
- 和目标一样，战略指标是公司从「汇报进展」转向「验证假设」的那一步。

## AI 在哪一层

默认**不联网、不调模型**，全部规则是确定性的、可审计的。要 AI 就显式配置任意 OpenAI 兼容端点：

```bash
export QO_LLM_BASE_URL=https://api.deepseek.com/v1
export QO_LLM_API_KEY=sk-...
export QO_LLM_MODEL=deepseek-chat

qo digest --ai   # 在摘要后追加三行「只需人类关注的事」
```

AI 还能把会议纪要（或一段讨论记录）直接变成合规的决策记录和工作项：

```bash
qo notes notes.txt            # 只生成草稿，打印 JSON
qo notes notes.txt --apply    # 写入 org.json；每个工作项仍要过 outcome/metric/WIP 规则
```

模型只输出 JSON（decision + work_items）；缺 outcome 或 metric 的工作项会被丢掉（`dropped` 计数），不合规的会在 apply 时被拒并列出原因——AI 没有绕过规则的权限。

AI 的职责被限定在「**起草 / 归类 / 摘要**」：

- 帮你把一段抱怨写成合规的提案或工作项（写出 outcome 和 metric）
- 给 digest 写三行摘要
- 从不给人打分、不做监控、不自动做组织决策；所有记录是 JSON，人可读、可改、可删

## 为什么这是「管理」，不是「工具」

- **一切记录都在 `org.json`**：提案、会议、工作项、决策。可 diff、可版本化、可审计，不锁定在任何 SaaS。
- **规则在代码里**：`src/quietorg/rules.py` 的 `RuleError` 就是公司制度，测试就是制度回归。
- **钱是可算的**：`audit` 把会议时间换成钱，把「浪费」拆成「无产出的会」和「汇报类会议」两项，管理层第一次能看见沟通税。
- **反内卷是结构性的**：WIP 上限、产出导向、沉默通过，让「显得忙」不再有收益。

## 项目结构

```
src/quietorg/
  model.py    提案 / 会议 / 工作项 / 决策 四个登记表
  store.py    org.json 原子读写
  rules.py    四条规则（RuleError 即制度）
  audit.py    沟通成本与浪费审计
  ics.py      日历导出（.ics）解析，用于导入前的成本基线
  digest.py   替代例会的摘要
  llm.py      可选 AI 层（OpenAI 兼容端点）
  notes.py    纪要 → 决策草稿（规则校验后才落地）
  cli.py      qo 命令
tests/        53 个测试
examples/     演示脚本
```

## 限制与下一步

- 目标树最多三层，父目标达成/放弃时不会自动结束子目标；子目标需要各自 review。
- 目前是单组织、本地 JSON；多人协作靠 git 合并 `org.json`（冲突时后写者刷新即可）。`--org` 默认读 `$QO_ORG` 或 `./org.json`。
- 没有 Web UI / 机器人；优先做规则和审计的正确性。
- AI 层目前是 digest 摘要 + 纪要→决策草稿（`qo notes`）；下一步：把提案里的反对意见归类成可投票的选项。
- 会议纪要转草稿需要配置 OpenAI 兼容端点；没配置时 `qo notes` / `qo digest --ai` 会明确提示，不会偷偷调别的服务。
- 没有权限系统：谁能不能否决由团队约定，`resolve` 记录决策人。

## License

MIT
