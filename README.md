# CoC Runner

本地优先、中文优先的《克苏鲁的呼唤》第七版半自动跑团助手。

当前仓库同时包含两条仍未完全合流的产品线：

- **受监督跑团后端**：FastAPI、确定性骰子与效果结算、秘密隔离、人工审核、存档/恢复/回滚、知识检索和浏览器 playtest UI。
- **AI Sandbox 塞博斗蛐蛐**：本地 Ollama generated full-auto demo、调查连续性/NPC 证词/线索图质量层、Tkinter dev GUI、场景包导入、观战回放与公开安全 artifacts。

AI Sandbox 已达到可供内部演示的 dev 状态，但仍是 non-authoritative、artifact-oriented 的独立链路，不代表 production canonical integration。

## Current Status

| Area | Status |
| --- | --- |
| Deterministic rules, review gate, secret-scoped session state | Implemented and heavily tested |
| Local browser playtest/KP/investigator workflows | Implemented, dev-oriented |
| Real localhost Ollama cyber-cricket run | Working with profiled `qwen2.5:1.5b` path |
| Scenario variants and local public-safe scenario packs | Working in dev GUI |
| Observer replay/search/outline/diagnostics | Working, currently over-fragmented |
| Portable PyInstaller GUI build | Demonstrated, not an installer or signed release |
| Remote-user authentication and production deployment | Not ready |
| AI Sandbox to authoritative review-gated session integration | Not implemented |

See [Project System Audit](docs/project-system-audit.md) and
[Short-term Roadmap](docs/short-term-roadmap.md) for the current M3/MVP boundary.

## Quick Start

### Windows 便携跑团入口

已构建的窗口版需要整个 `CoCRunnerInternalLauncherWindowed` 文件夹，包括 EXE
和 `_internal/`，不能只复制 EXE。把文件夹放到可写位置，双击
`CoCRunnerInternalLauncherWindowed.exe`，选择“创建本地团”或“继续本地团”；
随后在浏览器中完成主持、人物行动和人工审稿。无需安装 Python、准备源码仓库
或打开 PowerShell；本地模型未配置时仍可人工和确定性游玩。

本地团存于该程序文件夹的 `local-data/campaigns.sqlite`，试玩另库存放。
关闭启动器会停止它自己启动的服务，不会删除存档。搬迁时先关闭启动器，保留
整个程序文件夹及 `local-data/`，或用启动器的单文件备份导出与恢复；不要覆盖
自己的存档。便携版使用浏览器工作区，不包含可选的 Electron 开发工具。
如果“继续本地团”提示无法读取存档，等服务退出后可直接点击“从备份恢复”。
先核对备份，再决定是否替换；取消不改变存档，恢复时会保留原坏档的本地副本。

新浏览器或搬迁后看不到自己的团时，在“会话工作区”输入已保存的角色码，点击
“找回我的工作区”。无需修改旧加入地址；只进入该码对应的主持人或调查员视图，
不重置权限或修改游戏记录。请保管主持人恢复码，没有有效码时联系主持人。

快速人物卡默认不发放武器或弹药；如需预设配枪，请在对应席位的“可选武器”中逐人选择，
核对人物定位、时代、取得依据和初始弹药。原创剧本和续场替补同样如此；旧存档与导入卡的武器保持原样。

完整人物卡可以分次填写：在创建页点击“保存未完成人物卡”，稍后从“我的人物草稿”继续。
草稿仅当前浏览器可见，包含私人背景与 Keeper 秘密；不会加入开团可选卡，也不会创建游戏。
原始骰点与年龄补正进度可跨重启续验，最终定稿和技能规则覆盖仍须重新人工确认。
新版本草稿不会被旧标签页覆盖。换浏览器或设备前，可在草稿库下载 `.coccharacter` 私有备份，
再从草稿库选择文件载入；文件含私人背景和 Keeper 秘密，不能公开分享。载入创建独立新草稿，
不覆盖旧卡、不自动保存，也不恢复定稿确认；文件自带骰点只作未验证参考，不冒充本机验骰。
已应用的年龄补正和当前技能、装备原样保留，不会自动重算；最终数值仍须 Keeper 复核。
完整游戏进度请另用启动器的本地存档备份与恢复。
完整建卡定稿时按房规核对社会背景、核心动机、信念、人际联系、地点、宝物、特质及心理弱点。
缺项可先存草稿；本团另有人工裁定时，Keeper 需明确确认背景例外并填写理由，不能借技能规则覆盖绕过。
心理弱点只进入本人和 Keeper 的背景档案，不进入公开人物介绍或 AI 上下文；旧卡仍可查看和继续使用。
建卡页可按本团预算建立购点草案（默认 460 点），核对八项基准属性总和与范围；幸运不计入预算。
INT/SIZ 低于 40 必须有 Keeper 特例理由。购点基准不包含年龄补正；当前属性若经年龄补正或人工修改，
定稿时需另写差异说明并重新复核，不会把当前值冒充原始购点或本机掷骰证明。草稿备份保留基准，不携带确认勾选。
购点或手工建卡可单独掷初始幸运（3d6 × 5），不动八项属性、技能或购点预算；同一草案重复点击和重启均不重掷。
15–19 岁的第二次幸运在年龄补正时处理并取较高值。标准骰点改为购点时，幸运部分单独保留来源。
人物草稿备份中的幸运记录载入后只作未验证参考，不冒充当前本机凭据；原始骰点与 Keeper 最终确认的幸运分开保存。

Keeper 待办按页面版本提交；另一页已更新时，旧页不能覆盖处理结果。冲突页仅临时
展示未保存备注，核对最新状态后需人工重新填写，不会自动重试。新版和旧版主持台
均如此；直接调用待办状态 JSON 接口也必须提交整数 `expected_state_version`。

新版主持台恢复自动存档或命名存档时，同一份确认重复发送只打开同一个独立副本。
副本继续游玩后的进度不会被旧确认重置，重启后也能核对原恢复记录；若要另建一份，
请重新查看来源并再次明确确认。旧版缺少来源确认信息的表单需重新打开，不会猜测恢复。
副本的主持人恢复码已轮换时，旧恢复确认不再授予访问，须使用副本当前有效的恢复码。

主持台的“新行动接收区”会只读接收调查员声明，显示人物、地点和原可见范围，
不打断正在写的裁定。桌面变化后，旧页不再提交；点击“在新页核对并处理”打开
最新主持台，原页保留未提交文字供自行复制。接收可暂停，不自动掷骰、审稿或调用 AI。

原创剧本也可对一条待办使用“准备离线待审草稿”：整理原声明和原接收人共同可见的已结算检定，
无需配置本地模型。Keeper 补写实际后果再确认；退回仍保留原待办。未选声明不受影响，
草稿不会发布、改变可见范围、发放线索、修改数值或推进时钟。

人工裁定若因版本、可见范围或确认缺失被拒绝，文字保留在仅 Keeper 可见的当前页副本。
填回只恢复文字，来源、接收者及确认必须重新选择；原声明已处理时只供复制参考，
不会自动重试或写入存档。刷新或关闭前请先处理副本，不同的新文字不会被覆盖。

审稿时收到新行动导致页面过期，可选“保留文字并核对新桌面”。正文和备注只带到最新主持台的
同一份草稿，不附带原确认，不会发布；如草稿已结束，副本只供 Keeper 复制参考。

新建“雾港钟声”时，旅店公共厅和钟楼外侧广场均可直接走访或分组调查，不强制先找脚印。
完整核验脚印或短信，任一线索都能推进开场。核对账册后，任一路线均可开放机械层；
物证路线不要求先拿到短信，也不会替阿岚作证。部分信息仍需核验，开放机械层不会自动开放潮洞、
移动人物或完成救援。模板更新不改写已经保存的旧团本。
新团确认实际救援后，可撤回码头、旅店或钟楼再由 Keeper 结案，无需为了结局重返潮洞；
完整结局仍须保全货签，未决行动和计时条件照常检查。旧团若保留潮洞地点限制，仍需明确人工例外，不自动升级。

主持台和旧版工作台都可进入“完整待办 / 处理记录”。长局提醒不再局限于首页前几条：
可按状态、类别、地点或备注搜索，直接处理任意一条、调整优先级，并回顾已保存的私密说明。
提交后回到查询页面，刷新不会再次处理；理智后续仍须人工填写标签和持续回合。

调查员可在私人笔记下另写一段摘要，选择同地点、在场的队友申请交流。Keeper
核对来源并修改、批准最终文本后，只有所选队友能收到；未批准前本人可撤回。
原笔记与后续私密修订不公开，交流内容仍是未经证实的个人意见，不自动授予线索。
续场只为留队调查员保留已交付摘要，新角色不会继承旧角色的私密交流。
主持台会提示待审的玩家交流；在“完整待办”选择“玩家交流申请”，可集中搜索和
处理线索分享、NPC 转述、笔记摘要。只处理选中申请，提交后可直接回看决定，刷新
不会再次交付；私人原文与后续证言仍按各自的可见范围隔离。

线索分享审批中，可逐项预览并勾选分享者已知的地点，一次确认后交给同一批接收人。
自己的分享表单过期时，重新核对页会保留仍有效的收件人、地点和说明；范围已经变化则需重新勾选。
重新点击提交前不会创建请求，也不会改变谁能看到线索。
默认只分享线索；地点介绍不移动人物、不解锁入口，也不附带其他线索。完整待办可回看本次介绍的原文。

原创剧本的线索可另写一段玩家资料，例如信件、抄件或可公开的阶段性真相。Keeper 在裁定时
可预览全文；只有完整获知线索或经 Keeper 批准接收线索的调查员，才能在自己的「已知线索」
阅读和查找资料。部分提示不交付原件，公共回顾和导出不自动附上资料。

原创剧本中标为「由 Keeper 开放」的地点，可在主持台「地点信息介绍」里另选「开放前往」。
所选调查员可自己提交前往请求，再由 Keeper 确认抵达。发出许可不会移动人物、公开给其他人，
或绕过按线索开放的地点；只发送地点介绍仍不会开放前往。

调查员的“我的调查回顾”可按正文查找本局所有可见的旧发言和裁定，翻页保留关键词。
写到一半时，可在调查员工作区的「私人行动草稿」保存文字，关闭后以同一角色加入码重开。
草稿不出现在主持台或回顾中；填回时只补文字，默认私密，仍需本人确认提交。更换加入码不会把旧副本交给新码。
结案后仍可清除自己的副本。完整备份含私人草稿，不应直接转发给同伴。
搜索只读，不检索其他角色的私密信息或未审草稿；可清空搜索返回完整历史。
同页的「已知线索」可另按标题或正文搜索，只有一条命中时自动展开。线索和历史各自筛选；
别人的私密材料与尚未发现的线索不计入结果。
续案按原线索身份保留各调查员已知的归档材料；同名或摘要相同的线索仍可分别引用。
已获知的临场线索也保留，不受剧本编写条目上限影响。既有归档和引用继续有效。
连续团超过 100 份前案归档仍可接续。往期案件和 Keeper 的世界交接按原权限分页查看，不会清掉最早的记录。
在“继续本地团”的会话目录中，未结束案件始终放在前面；每个团的往期案件折叠显示，可翻到较早或最早的一页。

启动器默认只在本机提供工作台。若玩家设备与主持机在可信局域网内，可先「创建 / 继续本地团」，
再选「开放局域网玩家入口」，指定一个已创建的团和主持机的私有 IPv4 地址。
可以点「列出本机地址」，在显示的网络接口中选与玩家同一可信局域网的地址，也可手填；列出地址不会开放入口。
没有证书时可点「准备本机证书」，不需要另开终端。它按所选 IP 在本机生成或复用一张 30 天的 HTTPS 证书，
不会开放入口、安装证书或改变系统信任。导出的是公开 `.cer`；通过另一可信渠道与玩家核对 SHA-256 指纹，
请玩家只在其设备支持时信任这张端点证书。如果设备无法这么做，请改用双方已经信任的证书和私钥；不要忽略浏览器警告。
私钥只保留在主持机的本地磁盘，并且只能由当前 Windows 用户读写；不会在网络共享生成密钥，也不会复用权限变宽的私钥。
私钥不进入跑团备份，不能发给玩家。IP 或证书变更后需重新核对。
在 Windows 上，所选地址的网卡必须处于「专用网络」；公用、域网络或无法确认的网络不会开启玩家入口。
若进行中切换到未确认的网络，玩家入口会关闭，仍可在本机继续。程序不会改防火墙，也不需要批准同时放行公用和专用网络的提示。
证书须包含该 IP，并已被玩家设备信任；不要跳过证书警告。只把显示的地址和各自的调查员加入码私下交给玩家，
不发送主持人恢复码。此入口只开放该团的调查员页面，不提供主持台、其他团或 AI 工具；
手动关闭入口或退出启动器会停止连接，正式记录仍留在主持机。不会自动配置防火墙、端口转发或云中继。

Keeper 可从主持台或回顾页进入“本局完整记录”，按正文、记录者、类型及公开/受限范围查阅全部正式历史。
这是仅主持人可访问的只读页，含私人或小组记录，不要直接转发或投屏；公开回顾与调查员权限不变。

误读或笔误可在主持台“核对 / 更正已登记线索正文”中处理，包括已公开的线索。
Keeper 核对完整正文和原知情范围后明确确认；更正原因仅主持人保存，旧历史不重写，
线索归属、角色数值与模组触发规则不变。续场保留原调查记录，并标注本人可见的后续更正。

续场时会为原知情者保存线索完整正文，往期案件可搜索原文末尾并展开阅读，段落和换行不丢失。
写行动时可以在当前表单查阅、选择自己的往期线索，不用离开页面；选材不会发送行动或改变私密选项。
在主持机上，若同一浏览器已分别加入前后两案的本人角色，往期案件可在新标签页打开自己的原案回顾。
此入口不会授予旧案权限，不把自由填写的私人尾声复制进续案，玩家局域网入口仍只访问当前会话。
换场后更新操作区会保留原选材的名称，可重新核对并手动选回原版本，不自动把旧引用套用到新场景。
摘要仍保持简短；旧档若只有摘要会明确提示，不自动向前案取文或补写。主持人更正正文支持最多 8,192 字，原知情范围不变。

设置、采纳或推进游戏内时间，以及主持人人物状态修正，成功后会返回主持台的已保存回执。
刷新只读，不再次计时或改数值；旧回执显示当时结果，回滚失效后不会重新应用。

伤势休养与魔法值恢复也会跳转到已保存回执，刷新不再重交表单。主持人的“本局完整记录”可重新打开回执，
核对当时 HP／MP、已消耗时间，以及新记录中的医学、体质和恢复骰；旧记录缺少骰点快照时明确提示，不从当前人物卡补写。

确认模组结局后会回到已保存的结局页，刷新不会重复结束本局。重启后仍可回看原尾声；若已回滚，旧链接会提示以当前状态为准。
在启用角色加入码的团中，Keeper 可在同一次结案中写全桌公开尾声，以及每位真人调查员各自的个人尾声。后者只在主持台、该调查员的工作区、回顾及「我的记录」中显示，不进入全桌公开记录，不自动带入下一场，也不改变角色状态。未启用角色隔离的旧团可以只写公开尾声，或先创建受保护副本。
结局提交失败时，已收到的尾声、私密备注与例外说明会留作本页只读副本。可只填回同一结局的文字，重新审阅与确认；
不会恢复旧版本或确认勾选，不覆盖当前页另写的内容，也不自动重试。副本未保存，刷新或关闭前请先处理；已结案时只能复制参考。

既有 NPC 临时需要参加冲突时，可在“NPC 与对话”中选择“补齐战斗资料”，无需登记同名替身。
首次登记可明确填写已有伤势；修订资料不回满 HP、不重发既有弹药，也不清除故障或改变知情范围。
战斗、追逐或伤害尚未结算时不能修改。资料由 Keeper 单独确认，保存后只读回看；枪械换装与生命值裁定不混在此入口。

开发者在依赖已经安装的环境下构建：

```powershell
powershell.exe -NoProfile -File scripts/Build-InternalLauncherExe.ps1 -Windowed
```

输出位于 `build-artifacts/internal-launcher-exe-windowed/dist/`，游戏服务、中文
界面及必要本地资源一并打包。构建脚本不安装依赖或下载模型；这仍是本地开发
构建，不是安装程序、签名发行版或公网部署。

### 源码开发入口

Python 3.12 is the required baseline. Do not create the virtualenv from a
Windows Store `WindowsApps` shim.

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
python -m pip install -e .[dev]
python -m pytest -q
```

Windows-specific setup and repair:

- [DEV_SETUP_WINDOWS.md](DEV_SETUP_WINDOWS.md)
- [WINDOWS_PY312_REPAIR.md](WINDOWS_PY312_REPAIR.md)

## Inspect Or Execute The Bounded Demo

中文优先的短入口把零网络检查与显式单次执行分开。建议始终先检查：

```powershell
.\.venv\Scripts\python.exe -m coc_runner.cli.bounded_demo inspect
```

该命令只准备固定 `original-demo` 请求并显示公开安全 metadata；不会创建
transport、启动或调用 Ollama，也不会消费 provider budget。需要机器可读输出时追加
`--json`。检查结果中的下一步命令会保留当前选择的 variant、fixture 与 model；JSON
输出同时提供可直接执行的 `next_command` 字段。
其中 prompt 内边界提示与执行安全边界会分开显示；即使检查 baseline 对照，执行结果
仍不会自动批准，并且始终需要 Keeper 审查。

只有 operator 已确认本地 Ollama 与模型可用时，才显式执行一次：

```powershell
.\.venv\Scripts\python.exe -m coc_runner.cli.bounded_demo execute-once `
  --authorize-localhost `
  --budget 1 `
  --confirm DEV_ONLY_SINGLE_SHOT
```

执行入口仍只允许 localhost、固定 fixture 和一次预算；没有 retry、loop 或第二次
调用。Raw provider body 与 rendered prompt 不会输出或保存，sanitized result 仍需
Keeper 审查。CLI 不会自动启动 Ollama、下载模型、切换外部 provider 或写入正式团务
状态。

原有 `ai_sandbox_bounded_demo_dry_run` 与
`ai_sandbox_bounded_demo_execute_once` 模块入口继续兼容，供既有脚本与回归测试使用。

## Run The Supervised App

```powershell
.\.venv\Scripts\python.exe -m uvicorn coc_runner.main:create_app --factory --reload
```

Useful local entrypoints:

- API docs: `http://127.0.0.1:8000/docs`
- Main app: `http://127.0.0.1:8000/app/`
- Playtest UI: `http://127.0.0.1:8000/playtest/sessions`

The normal app now uses the isolated, Git-ignored
`build-artifacts/local-app/coc_runner.sqlite` by default. The historical
`data/coc_runner.db` is read-only and rejected before the app opens a database
connection. To continue a particular local run, keep its isolated DB file and
use the same explicit `COC_RUNNER_DB_URL`; do not point the app at the historical DB.

The internal desktop launcher now offers **创建本地团** and **继续本地团** above its
existing Demo actions. Those buttons use `local-data/campaigns.sqlite`, which
is Git-ignored and separate from the disposable Demo DB under `build-artifacts`.
原创剧本编写台可保存未完成内容，并从“我的私有剧本草稿”继续；不必先填完或创建游戏。
剧本可选填建议时代（JSON 字段 `suggested_campaign_era`：`1980s`、`1920s` 或 `modern`）。导入或重新打开可预填新团时代，但 Keeper 仍须确认实际时代和财务参考表；续场保持前案设置。
也可填写第 1 日的建议开场日期和时刻（例如 `1983-08-26`、`20:30`）。新团会预填主持台时钟，Keeper 可调整并须明确确认；预览、导入及开团都不会启动时钟或发布固定事件。日期是全桌对照手稿用的，不改变检定、计时或事件条件。续案沿用已确认的时钟日期；没有日期的旧存档可在主持台补登一次，不会改变旧记录或推进时间。
也可定义最多 8 项个人计量（如「潮引」）。开始后在主持台“队伍、物品与共享”逐人核对并登记；每位调查员只看到自己的数值。计量不替代规则检定，下一案按该剧本的初值开始。
场景、线索、NPC 和结局可按需增加，并通过条目目录定位；编号与交叉引用保持不变。
一条原创线索可在主要、备用路径之外再登记至多两处补充来源，填「场景编号｜方法」，一行一条；同一地点也可有不同方法。核心线索仍须有两处不依赖自身开放的基本取证地点，补充路径也不能被该线索锁住。无论从哪里取证，仍核对同一条线索，由 Keeper 确认发现与接收范围。
每份剧本最多 32 个场景、64 条线索、32 位 NPC、16 个结局，内容与草稿备份各限 256 KiB；更长的故事可拆为连续团案件。增加空位不会自动保存、创建游戏或调用 AI。
在原创剧本或续案编写台选择「下载可开团剧本」，可带走已经通过内容检查的 JSON，不必先建团或填写队伍。
另一台电脑可从「编写 / 导入原创剧本」导入并预览；导入和下载都不会改动原团。文件含 Keeper 隐藏资料，请勿发给玩家。
NPC 可选填 Keeper 私有的战斗资料与枪械／初始弹药，主持手册会列出初始 HP 与装备。
表单、私有草稿及原创剧本导入／导出均保留配置；未配置的人物不会自动补数值，配置本身不介绍人物或开战。
剧本导出只含初始配置，不包含旧团伤势或已消耗弹药；接续同一人物应走下述跨场次回忆流程。
主持台“登记即兴 NPC”也可核对这些资料，只初始化新人物；隐藏准备、公开介绍与加入战斗分别确认。
登记失败保留填写内容，成功后刷新只读取登记回执，不会重复创建人物。
各场景可选择起初可前往、取得必要线索后开放，或由 Keeper 临场开放；进入条件只决定主持台的通行资格，不自动移动队伍或公开隐藏地点。编写时会检查取证路径是否互相锁死。

按线索开放的场景也可填写备选取证路线，例如必要线索填「1」、备选路线填「2；3,4」，表示核实 1 后，还须核实 2，或同时核实 3 与 4（顺序不限）。每条路线都须能从目的地以外取得，失败后只获得下一步方向不算核实。Keeper 介绍地点与调查员提出前往请求仍是各自独立的决定。
若全桌在开场就知道某个「起初可前往」的地点，可在编写时单独勾选公开其标题和描述，例如村里的旅店或寺院。未勾选仍由 Keeper 临场介绍；不会公开地点的线索、NPC 或主持提示，也不会移动人物。旧剧本保持原设定。
Keeper 裁定获得入口线索后，可在回执里预览并介绍可前往的地点，只发给自己勾选、且已知全部入口线索的调查员。调查员可从「已知地点」把可前往的目的地填入行动表单，或在表单中自行选择。仅知道私密叙事、未收到正式地点介绍时，只填私密文字，不建立正式目的地。前往请求只给本人和 Keeper，不会移动任何人；因版本变化或提交失败而填回文字时，仍保持私密，目的地须重新核对。Keeper 可在“分队移动 / 汇合”按原请求确认，锁定、改道和冲突中的移动仍需人工处理。

分队后可在「与队友分享线索」中同时提请介绍自己已知的地点。地点和线索都需 Keeper 核对接收人后交付；勾选请求不会让对方预先看到地点，也不会代替队友提出前往。
同地点的真人调查员各自从角色视图请求同一目的地时，Keeper 可在「一起前往」勾选实际同行者，明确确认后一次移动。未选者保持原地和原待办；各自的请求正文仍然私密，共同抵达说明仅同行者可见。

分处不同地点的调查员也可各自请求同一个已知、已开放的集合点，Keeper 在「分头抵达会合」一次确认。只移动确认的调查员，不传出各自的原地点、行动正文或私有证据；没提出请求或已撤回的人不参加。
多人确认遇到桌面更新或有人撤回时，重新核对页会保留 Keeper 刚填写的只读说明，并显示最新请求；不会恢复旧勾选、自动重试或让调查员看到未提交的说明。
NPC 可预设初始驻留地点与可见态度；开团后仍只供 Keeper 查看，须在实际所在地向当前分组单独介绍。切换主持视角不会带走 NPC，另行移动请使用“安排 NPC 去向”。
“时间与成长”可登记 Keeper 私有的 NPC 日程，按游戏日与时刻提示到点；时间推进不会自动移动人物。
设好游戏内时钟后，Keeper 可在同处确认推进到最近一批固定事件的时点，不用手算跨日时长。
已到点的事件须先处理才能用这个快捷入口；仍可手动推进。停在事件时点只推进时钟，不会自动发布事件。
已发布的事件会带着发布当时的游戏内时间进入 Keeper 记录、获准查看的调查员回顾和离线导出；若比计划晚发布，以实际发布时刻为准。旧记录缺少此字段时，不补造时间。
临时缺席的调查员用自己的角色码回来后，可点「我回来了」给 Keeper 报到。新行动接收区会显示待恢复的席位；Keeper 可另开一页核对出席，不丢当前草稿。报到不会自动恢复在场、替玩家行动、移动角色或取消之前的待办。
原创编写台也可预写 NPC 日程，并随剧本 JSON 与未完成草稿备份携带。第 1 日指本案首次设置或继承时钟的游戏日，载入后仍须 Keeper 到点核对；复制剧本不会复制旧团的执行或取消记录。

在原创编写台的「重大结果」中，可注明需要实际完成的结果、发生地点和仅 Keeper 可见的确认依据，再把结果编号填入相应结局。查到方法或到达时刻不会解锁结局；默认由在场调查员见证，再由 Keeper 记录正式结果。作者也可指定一名现场 NPC 作为回报人：Keeper 核对该 NPC 仍在结果发生地，选择在另一处实际接到回报的调查员，并把可公开的正文交给接收者。核实经过只留在 Keeper 历史中，不替玩家行动，也不会清除发生地的待办。撤离等替代结局可以不要求救援结果。
同一结局可以接受多条解决路径。例如“2,3；4”表示重大结果 2 和 3 都已确认，或单独确认 4；共同线索、固定事件与必要结果仍然不能省略。主持台会分路径列出欠缺的结果，不会自动结案。
若玩家后来的决定或剧情结果应排除原结局，在编写台填写「排除此结局的重大结果序号」。只有实际发生、经 Keeper 确认且未回滚的结果才会排除；玩家声明、AI 草稿或计划本身不算。涉及个人决定时，可勾选「这个结果须由真人玩家亲自声明」，要求 Keeper 关联一条在场玩家的待裁定声明。可另写一个要求该结果的结局，或由 Keeper 明确例外确认并记录理由；玩家回顾仍只显示公开尾声。
结局可以引用必要的固定剧情事件。在编写台“结局”填写事件编号；主持台会提示未到点、待发布或已跳过。只有本案由 Keeper 发布并仍有正式回执的事件才算满足；若事件可能不发生，请另备无需该事件的结局。开团、到点、跳过和回滚都不会自动结案。
执行时仍须核对人物实际出发地、目的地与目击范围。位置已偏离或还有更早日程时，先取消或重新安排，不会按旧计划传送人物；已处理记录保留在存档中，刷新或重启不会重放。
主持台正式叙事可明确选择“仅首次介绍，保留当前态度”，无需抄写后台状态；须先核对待公开的原态度、在场事实和接收者。此模式不能改态度、移动已在别处的人物、绕过待审草稿或关闭未裁定声明。
结局交接会保留原创与已参与剧情的模组 NPC 完整设定。下一场由 Keeper 显式带回同一人物，沿用原知情范围与证言听众，但不沿用旧案位置、不自动登场；缺少完整设定或知情名单的旧归档不能猜测重建。
有战斗设定的人物须额外复核伤势与装备，原样保留生命值、剩余弹药、枪械故障和排障进度，不自动治疗或补弹。缺少原始战斗记录、记录矛盾或仍有未解除战技效果时，不允许猜测接续。
战斗或追逐结束后，Keeper 可在“NPC 生命值裁定”中录入已裁定的治疗、休养、额外伤害或修正结果；前后数值与理由保留为私密正式记录。此入口不替代急救／医学检定，不推断死亡或治疗时长，从零生命值恢复需要额外明确确认。
调查员新受重伤且仍有 HP 时，主持台与完整待办提供一次“重伤意识检定”。Keeper 核对后由系统使用人物卡体质掷骰，成功保持清醒、失败昏迷；不治疗、不解除重伤、不自动判死，结果仅 Keeper 与伤者可见。旧存档缺少本次检定绑定时仍须人工核对，不从提醒文字猜测或自动补掷。

昏迷、仍需抢救或本次重伤意识尚待裁定时，调查员的主动调查检定暂不掷骰，也不消耗已有的 Keeper 检定请求或孤注一掷授权。仍可留下待恢复后的行动意图；专用伤势裁定与同伴救助保持可用。恢复清醒后刷新工作区，可继续核对原请求，不必重建行动。
施救时只检查治疗者能否行动，不限制伤者接受同伴治疗。如果 Keeper 确认的治疗已解除重伤且伤者清醒，相关旧意识待办随治疗回执一并收束，不会补掷已不适用的检定。

战斗主动行动与追逐准备、移动、攻击同样先核对行动者伤势，不会让昏迷或仍待意识裁定的角色先耗弹、使用行动位或 AP。若攻击声明后情况改变，Keeper 可在主操作区明确撤回尚未掷骰的近战、战技或追逐射击声明；原记录保留，撤回原因仅 Keeper 可见，不改旧骰点，也不返还已经使用的资源。撤回后再处理伤势、推进顺序或确认退出冲突。

防御回应也会先核对伤势；多目标扫射在最后一人回应时重新核对所有目标，避免沿用角色昏迷前的选择直接攻击。Keeper 可明确撤回尚未结算的 NPC 近战、战技、射击或整段扫射；原声明、已保存的防御骰和行动消耗保留，私密回应只在原有权限内可见。撤回不是命中、躲开或伤害结算，也不返还瞄准；无法防御时的攻击后果仍由 Keeper 按规则另行裁定（核心规则书 PDF p86、p90）。

目标已经昏迷但仍有 HP 时，主持台也提供“Keeper 裁定：目标无法防御”：分别确认昏迷事实和本次攻击，不代替玩家选择防御、不伪造对抗骰。近战按无法防御规则处理，Keeper 可明确免去攻击骰；枪械仍按人物卡处理命中、射程、连射、护甲与故障，不能免骰。HP 到零即停止后续普通攻击，不自动确认死亡。仅缺席、意识待判、战技和多目标扫射不能使用此入口绕过玩家回应。NPC 近战贯穿需在战斗资料中显式核对，不按武器名称推断。
草稿保存在本机团务库，访问凭证由当前浏览器保管。更换浏览器或电脑前，请在草稿库下载
`.cocdraft` 备份，再从编写台导入；备份含 Keeper 隐藏真相，不要发给玩家。
Closing the launcher stops its service but leaves the local campaign save in
place. Keep a backup of `local-data/` when moving or reinstalling the project;
the launcher does not automatically import earlier Demo sessions into a campaign.
The launcher also provides **备份本地团** and **从备份恢复**. Backups are consistent
SQLite snapshots under `local-data/backups/`, paired with a same-named `.json`
checksum file. Keep both files together and private: the database contains
Keeper-only and investigator-private material. Stop the local service before
restoring; the old campaign file is preserved as another local backup, and
invalid or incompatible backups are refused instead of being applied.
除了文件校验和，启动器也会确认跑团记录、历史快照与恢复节点能被游戏读取；无法读取的备份不会覆盖当前存档。
如果坏档的开场快照仍可核对，其他健康案件可以继续。若坏档是已交接的续案，旧案仍可查看回顾，但保持只读，
不会另开重复续案；请先从启动器核对或恢复团备份。如果无法确认坏档归属，系统不保存可能造成分支的操作。
主持人从旧链接打开坏档时，也能直接选择「查看历史并安全恢复」；预览不会保存，确认后只创建独立副本。
从续案恢复的副本会保留当时的已知事实和人物状态，不会成为原前案的第二条续案。调查员需要新的角色加入码；
若本页正在填写行动，发现坏档后会停止同步和提交，原文字暂留在当前标签页。
换电脑时，可用 **导出单文件备份** 保存一份 `.cocsave`。点击 **从备份恢复** 选择文件后，
启动器先校验并显示将恢复的会话数和最近的剧本名，再请 Keeper 确认替换。
取消不会留下解包副本；确认时若原存档或所选备份已经变化，需要重新核对。
导出不会覆盖已有文件，请继续妥善保存所选备份。
同一存档仍被新版本主持服务或玩家入口使用时，启动器会拒绝恢复，即使它们运行在另一个端口。
恢复前也请关闭使用该存档的旧版程序或外部 SQLite 工具。
大型存档会自动导出为无损压缩的 `.cocsave`；请用支持压缩备份的新版本恢复。
导入会先核对文件大小、磁盘空间和完整性，再允许替换原存档。超出便携包上限的存档仍可用“备份本地团”备份。

## Run The Dev Cyber-cricket GUI

Start the local provider yourself, then run:

```powershell
.\.venv\Scripts\python.exe scripts\run_ai_sandbox_cyber_cricket_gui.py
```

The GUI is dev-only. It may launch the explicit localhost runner when the
operator requests a run, but generated observer artifacts remain:

- `public_safe=true`
- `dev_only=true`
- `not_authoritative=true`
- `raw_provider_body_persisted=false`
- no production DB, canonical mutation, review enqueue, or table-loop

Generated output belongs under `build-artifacts/` and is ignored by Git.

## Engineering Boundaries

- Deterministic code owns rules truth.
- AI output is structured and non-authoritative until human review.
- Private investigator/KP data must remain scoped.
- Core clues require fail-forward support.
- User-facing output defaults to Simplified Chinese.
- Prompts live under `src/coc_runner/prompts/`.
- Generated artifacts, model caches, EXEs, and `_internal/` are never committed.

Core policy documents:

- [MVP_SPEC.md](MVP_SPEC.md)
- [review_policy.md](review_policy.md)
- [SCENARIO_AUTHORING.md](SCENARIO_AUTHORING.md)
- [house_rules.md](house_rules.md)

Knowledge ingestion remains text/Markdown-first. See
[KNOWLEDGE_INGEST_LIMITATIONS.md](KNOWLEDGE_INGEST_LIMITATIONS.md).
