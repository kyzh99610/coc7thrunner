# 开发说明

## 准备

需要 Windows 和 Python 3.12。请用 python.org 的安装包，不要用微软商店的版本，它建出来的 `.venv` 不稳定。

```powershell
py -3.12 -m venv .venv
```

```powershell
.\.venv\Scripts\python.exe -m pip install -e ".[dev]" -c requirements-tested.txt
```

`.venv` 坏了就删掉重建。

## 运行

打开启动器窗口：

```powershell
.\scripts\Start-Launcher.cmd
```

只开网页服务，改了代码会自动重启：

```powershell
.\.venv\Scripts\python.exe -m uvicorn coc_runner.main:create_app --factory --reload
```

然后打开 <http://127.0.0.1:8000/>。接口文档在 `/docs`。

### 用哪个数据库

- 网页服务默认用 `build-artifacts/local-app/coc_runner.sqlite`。要换，就设环境变量 `COC_RUNNER_DB_URL`。
- 启动器只用程序文件夹里的 `local-data/campaigns.sqlite`，不看环境变量。
- `data/coc_runner.db` 是早期的正式数据，程序会拒绝打开它。不要绕过，也不要拿它做测试。

## 测试

```powershell
.\.venv\Scripts\python.exe -W error -m pytest -q -W error
```

警告按错误处理。整套要跑一个小时左右，平时只跑相关的文件就行。龙与地下城的都叫 `tests/test_dnd_*.py`，其中 `test_dnd_full_campaign.py` 只用页面上的按钮把自带剧本打完。改了自带的克苏鲁剧本，要跑 `test_scenario_flow.py`：每个地点、线索和结局都要走得到，少了任何一条线索也要能结局。测试都用临时数据库。

写测试时：

- 新的规则和新的可见范围都要有测试；
- 查行为，少查文字。文字改得很勤；
- 自己打开的 `sqlite3` 连接要用 `closing(...)` 包住，不然 Windows 上删不掉临时文件。

## 打包

```powershell
.\.venv\Scripts\python.exe -m pip install -e ".[launcher-build]" -c requirements-tested.txt
```

```powershell
.\.venv\Scripts\python.exe scripts\build_exe.py
```

结果在 `build-artifacts/跑团桌/`。脚本会先在空文件夹里把新程序完整地开关一遍，通过了才换掉旧的，存档不动。

旁边还有一个 `ttrpg-master-<版本>-windows.zip`，里面没有存档，可以直接发给别人。

## 发布新版

1. 改 `pyproject.toml` 和 `src/coc_runner/__init__.py` 里的版本号，两处要一样。
2. 在 `docs/releases/<版本>.md` 写这一版有什么新东西。
3. 合并到 `master`，再推一个标签，例如 `v0.7.0`。

GitHub 会自己打包、检查、发布（`.github/workflows/release.yml`），下载页上就有了。推标签前想先试一遍，在仓库的 Actions 页面手动运行 release：只打包和检查，不发布。

`requirements-tested.txt` 是测过的依赖版本，打包用的就是这些。要升级依赖，先跑完整套测试，再改它和 `pyproject.toml` 里的上限。

## 代码在哪里

| 位置 | 做什么 |
| --- | --- |
| `domain/` | 克苏鲁的规则、数据结构、谁能看到什么。不碰网页，也不碰数据库 |
| `application/` | 一次操作的完整过程。`session_service.py` 是主要入口，`session_messages.py` 是给人看的话 |
| `dnd/` | 龙与地下城：`rules.py`、`bestiary.py`、`spells.py`、`features.py` 是数字和资料；`play.py` 是一张桌子上能做的每一件事，按题目拆在 `fighting.py`、`magic.py`、`powers.py`、`ground.py`（地图）、`packs.py`（背包和商店）、`resting.py` 等文件里；`view.py` 谁能看到什么；`service.py` 读写和撤销；`adventures/` 自带剧本 |
| `infrastructure/` | 数据库和存档文件 |
| `api/routes/` | 网址和表单 |
| `api/web_*.py` | 每块界面一个文件，直接拼 HTML |
| `api/dnd/` | 龙与地下城的页面和表单 |
| `api/static/` | 样式和脚本。`table.js` 负责不刷新页面就提交和更新 |
| `scenarios/`、`prompts/` | 自带剧本和给本地模型的提示词。`application/npc_voice.py` 决定模型替人物说话时能看到什么，`table_ideas.py` 给主持人出主意，`auto_table*.py` 让模型主持或补位，`dnd_help.py` 在龙与地下城的桌上做这两件事 |
| `launcher*.py`、`local_server.py` | 启动器窗口和它开的服务 |
| `lan_player_runtime.py` 等 | 给玩家设备用的入口 |

## 不能破坏的规矩

- **AI 只写草稿**。主持人批准的那一版才算数，之后也只参考批准的那一版。唯一的例外是主持人自己打开的“让 AI 主持或补位”，默认关着，见下一节。
- **秘密要隔离**。玩家的页面只能用 `domain/secrets.py` 投影过的数据，龙与地下城用 `dnd/view.py`。新加的字段先想清楚谁能看。
- **骰子和规则由程序算**，任何模型的输出都不能改它们。
- **每次修改都带版本号**。旧页面交上来的表单会被拒绝，不会盖掉新的结果。
- **存过的文字不能改，也不能拿来比对**。旧存档里保存的是当时的说法；检查旧记录只看结构。要改说法，就改显示的那一层。
- **核心线索不能因为一次失败就再也拿不到**。

## 界面用语

用简体中文，短句，常用词。

- 主持人（两边都这么叫）、调查员（只用在克苏鲁）、人物（不说 NPC）、团、剧本、场景、线索、加入码、存档。
- 按钮写会发生什么，例如“给出线索”，不写“提交”或“确认”。
- 报错说清楚哪里不对、接下来怎么办，不出现英文代号。

## 资料导入的限制

文字、Markdown 和简单排版的 PDF 可以导入。扫描件、表格和复杂排版的 PDF 读不出来。人物卡支持 JSON、CSV，以及 `coc7th rules and templates` 里那种 XLSX 空白卡。

## AI 主持和补位

开关存在存档的 `auto_table` 里：AI 当不当主持人，替谁玩。没打开过的团，存档里没有这一项。

- `domain/auto_table.py`：照剧本看，这里还能找到什么、能去哪里、谁会走进来、该不该收尾。
- `application/auto_table.py`：`next_step` 只看存档就能说出下一步该做什么，`advance` 做这一步。每一步都走主持人和玩家平时用的那些操作，所以规则、权限和版本号一样不少。
- `application/auto_table_words.py`：模型能看到什么、能从哪些选项里挑、它写的话怎么收拾。玩家的那一份只用投影过的页面数据。
- `application/scenario_reading.py` 和 `adventure_reading.py`：把一本现成的剧本分段读，再分步理成草稿；`reading_notes.py` 是两边共用的，`reading_room.py` 在后台跑。模型只填表，地点怎么连、核心线索够不够两条路、敌人太多怎么减，都由程序来定。
- `domain/company.py`：玩家叫上剧本里的人一起走，或者让他留下。克苏鲁的桌子用换地点时的“同行人物”把他带过去，龙与地下城的桌子记在 `auto.along` 里。
- `domain/off_limits.py` 和 `prompts/local_llm/always_system_prompt.txt`：不写未满十八岁的人带性意味的内容。后者接在每一份系统提示词后面，前者再把模型写的过一遍；新加的提示词不用自己写这条。
- `domain/table_claims.py`：玩家说“我早就拿到了”“我骰了大成功”，拿人物卡、已有线索和主持人讲过的话来对，对不上的不交给模型，直接回一句。引号里的话不管，那是说给剧情里的人听的。回答不能透露那样东西到底有没有。 行动里夹带的结果（“门自己开了”“上面写着凶手的名字”）由 `only_tried` 剥掉，模型只读得到他动手的那一半；模型写“老板交出钥匙”而剧本和人物卡里都没有这把钥匙，由 `without_gifts` 删掉。
- `application/straight_answers.py`：被问到的人一定要给出点什么。剧本里“有人问就肯说的话”先给模型用，模型两次都只写躲闪，就直接念剧本里的。刚写过的风声、烛光、眼神和已经讲过的句子，也在这里删掉。
- `application/what_stands.py`：谁在说话，前面讲定了什么。玩家问的是谁，就只留那个人自己的回答，旁人抢的话删掉；只剩旁人的话就再问一次。跟问题有关的旧话挑几条放进 `stands`，新写的话讲出口之前再核对一遍（`steady`，问“跟哪一条对不上”）。小模型这样问十次有四次是冤枉的，所以被点名的那一条要和新话并排再看一次（`steady_pair`），两次都说不行才算数。真对不上就带着那条旧话重写；还是对不上，那个人就把原来的话再说一遍。
- `application/auto_table_runner.py`：主持人电脑上的线程，每张桌子一条。给玩家设备用的入口没有它。

模型只在给定的选项里挑，再写几句话：掷哪一项、找到哪条线索、去哪里。选项由程序按剧本列出。答非所问就再问一次，还不行就用一个稳妥的默认做法；连不上就停下来告诉主持人。写出来的话会和这一桌还不知道的内容比对，照抄的句子会删掉。只是重念玩家原话、或者重复刚讲过的话的句子也删掉（`fresh`），删空了就换一句老实的“暂时没有别的变化”。

问法是试出来的，改之前先知道为什么这样问：

- 先问 `finds`（碰到哪条线索）再问 `roll`（掷不掷骰）。反过来问，每个试过的模型都会把线索塞给没在找的人。
- 玩家的 `does` 和 `says` 分两栏，引号由程序加。让模型在一段话里夹对话，它常用英文引号，答案就断在半句。
- 每次请求都关掉模型自带的重复惩罚，否则它不肯照抄线索标题。

拿同一套题考过几个模型（84 道规则题、一批裁定和讲述，RTX 3090 Ti）：

| 模型 | 规则题 | 线索判对 | 该掷才掷 | 线索讲全 | 一次裁定 |
| --- | --- | --- | --- | --- | --- |
| `qwen3.5:9b` | 18 | 91% | 60% | 80% | 2.5 秒 |
| `qwen3:14b` | 18 | 94% | 79% | 33% | 5.6 秒 |
| `qwen4:35b-a3b` | 42 | 96% | 95% | 63% | 3.7 秒 |
| 自己练的 4B 主持 | 52 | 92% | 91% | 85% | 1.9 秒 |

- 跑整局：9B 和 35B 都能从开头走到结局，克苏鲁三个人的短团一分多钟，龙与地下城四个人、七到十个场景的长团 7 到 10 分钟。35B 讲得好得多，只是爱自己添东西，所以提示词里写明了没有的地方要说死。
- 规则本来就由程序算，所以规则题考得差不碍事。把一页自己写的小抄放进提示词，9B 就从 18 道对到 49 道，比专门训练省事。
- 练出来的 4B 没有放进发布包，也没有公开。它判得不错，但是更容易说漏底细（没泄底 92%，9B 是 100%）。练过的玩家模型反而更难看出脾气，所以没有用它，改成把六种脾气写得更具体。让另一个模型盲猜是哪一种，18 次里：9B 从中 11 次到中 14 次，没练过的 4B 也是 11 到 14，练过的 4B 是 9 到 11。最难认的是“直率”。
- 一大一小同时用：9B 加 4B 都在显存里，一轮 5 秒。35B 拆一部分到内存、4B 留在显存，16 秒。35B 占满显存、4B 放内存，28 秒。

AI 玩家的脾气写在 `prompts/local_llm/auto_player_tempers.json`，存在 `auto_table.tempers` 里；没选的由程序分，同桌不撞。“本地 AI”页可以给 AI 玩家另选一个模型（`player_model`），没选就和主持人用同一个。

`tests/test_auto_table.py` 用一个乱选的假模型把八个自带剧本都打到结局。改了剧本或这一块，先跑它。

### 龙与地下城的那一半

开关是桌子上的 `auto`（`dnd/models.py` 的 `Sitting`）。分工和上面一样，线程也是同一套：

- `dnd/tactics.py`：打起来以后，怪物和 AI 的人物怎么动。全部走规则引擎，不问模型，所以一场架一定打得完。
- `application/dnd_auto.py`：`next_step` 看桌子说下一步，`advance` 做这一步。
- `application/dnd_auto_words.py`：模型看到什么、能挑什么、写的话怎么收拾。
- `application/dnd_auto_runner.py` 和 `api/dnd/desk_auto.py`：线程和页面上的开关。

几处想过的地方：剧本写明“检定过了会知道什么”，模型漏讲一大半时，程序把原文补上；好几轮没有进展，就把一条没走过的路推到大家面前；全队倒下不算结局，敌人走开，大家带着 1 点生命醒来；结局只在故事最后的地方才给选；整桌都是 AI 时，只有通向没去过的地方才许走回头路，否则它会在两个房间之间走个没完，到了最后一幕就完全不回头。

下面这些是用真模型跑整局才看出来的，假模型碰不到：

- 一道锁掷不开，不能一直催着掷。催两次还不行，就带大家去别处（`_sound` 里的 `late`）。
- 打倒的敌人要写进 `place.beaten`，否则模型会接着写它“还在蠕动”。
- 大模型偶尔在半句上停住、夹一个外文词，或者原地重复一个词被 Ollama 掐断。前两样由 `whole` 收拾，最后一样算答非所问，再问一次。

`tests/test_dnd_auto.py` 让假模型把自带剧本打到结局，也单独打很多场架。

## 规则工具箱

`toolbox/` 把规则和骰子做成模型能叫的工具。规则还是 `domain/` 和 `dnd/` 里那一份，这里只管问和答。

- `tool.py`：一件工具的样子。参数写错时回一句话，说清要改哪里，模型照着改了再叫。
- `coc7.py`、`dnd5.py`：各自的工具。标了 `keeper_only` 的，玩家那边看不到也叫不动。
- `skills/`：四页规则，Agent Skills 格式，用自己的话写。一页要放得进小模型的提示词，别写长。
- `asking.py`：程序自己问模型。最多查三次就必须回答。
- 小模型会说“我用工具算过了”，其实没有叫。所以该算的题它没查就答时，`asking.py` 把工具当表格给它填：先选一件，再抄数字，格式由模型服务保证。没学过叫工具的模型也能这样用。表格会引它把空格都填满，所以问题里没出现的数字、没提到的优势劣势一概不收。
- `finding.py`：不用模型的查找，“查规则”页用它。
- `mcp.py`：MCP 协议，没有用别的库。新版（2026-07-28）每次请求自带版本，旧版先握手，两种都接。
- `api/routes/mcp.py`：`/mcp` 和 `/mcp/<名字>`。只有这台电脑上的程序能叫，给玩家设备用的入口没有它。

有没有用，是拿 40 道新写的口语题考的（两套规则各 20 道，写题时规则页和工具已经定了）：

| 模型 | 什么都不给 | 给那页规则 | 规则加工具 | 一次回答 |
| --- | --- | --- | --- | --- |
| `qwen4:35b-a3b` | 26 | 35 | 40 | 2 到 3 秒 |
| `qwen3.5:9b` | 16 | 33 | 38，改完后 40 | 3 到 4 秒 |
| `qwen2.5:1.5b` | 14 | 没试 | 23 | 2 秒 |

“改完后”是指照着 9B 错的两道补了法术的别名和专注，所以那两道不算数。1.5B 太小，查到了也会说反。另有 171 道题是边考边改时用的，9B 从 58 道到 154 道。

`.claude-plugin/marketplace.json` 让这个仓库能直接当 Claude Code 的插件装，改完用 `claude plugin validate .` 查一遍。用法在[让别的 AI 软件用跑团桌的规则](ai-tools.md)。

## QQ 群

- `application/chat_table.py`：群里的一句话变成玩家页面会发的那个请求，桌上的事变成要发回去的话。它不知道 QQ 是什么。
- `infrastructure/chat_connectors.py`：官方机器人和 OneBot v11 两种接法，只管收和发。
- `application/chat_runner.py`：连线、断线重连、把两边接起来。
- `api/routes/chat_settings.py`：主持人的“QQ 群”页面。

测试都对着本机的假服务器，不碰腾讯的接口。给玩家看的步骤在[在 QQ 群里玩](qq.md)。
