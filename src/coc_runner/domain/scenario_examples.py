from __future__ import annotations

from typing import Any

from coc_runner.domain.check_difficulty import CheckDifficulty
from coc_runner.domain.models import (
    BeatCondition,
    BeatConsequence,
    BeatStatusIsCondition,
    ClueFailForwardTrigger,
    ClueProgressState,
    ClueStateCondition,
    CurrentSceneInCondition,
    KeeperPromptPriority,
    LanguagePreference,
    MarkSceneObjectiveCompleteConsequence,
    QueueKPPromptConsequence,
    ScenarioBeat,
    ScenarioClue,
    ScenarioConclusion,
    ScenarioPressureClock,
    ScenarioConclusionOutcome,
    ScenarioNPC,
    ScenarioNpcCombatProfile,
    ScenarioNpcFirearmProfile,
    ScenarioScaffold,
    ScenarioScene,
    SceneObjective,
    UpdateNPCAttitudeConsequence,
    VisibilityScope,
)
from coc_runner.domain.npc_investigation import InvestigationStart, NpcApproach, NpcInvestigationPlan


def build_whispering_guesthouse_scenario() -> ScenarioScaffold:
    return ScenarioScaffold(
        scenario_id="scenario.whispering_guesthouse",
        title="雾港旅店的低语",
        hook="一名旧友来信称旅店老板封死了地下储物间，却每晚都能听见门后传来低语。",
        starting_location="雾港旅店",
        start_scene_id="scene.guesthouse_lobby",
        tags=["调查", "旅店", "低语", "多路径", "原创短模组"],
        scenes=[
            ScenarioScene(
                scene_id="scene.guesthouse_lobby",
                title="雾港旅店大堂",
                summary="老式煤气灯照着空荡大堂，秦老板正反复擦拭柜台。",
                phase="investigation",
                revealed=True,
                linked_clue_ids=["clue.old_floorplan"],
                scene_objectives=[
                    SceneObjective(
                        objective_id="objective.lobby.observe_keeper",
                        text="确认老板是否在刻意回避储物间问题",
                        beat_id="beat.lobby_pressure",
                    )
                ],
                keeper_notes=[
                    "真相：维修工魏临被塌落的煤架困在储物间内；旧传声管把他的求助送到大堂。秦老板怕追究失修责任，先称门后无人，后来才承认当晚安排过维修。",
                    "按玩家问题逐层透露，不能把失态当成认罪。可请求老板陪同查账，也可找张嫂从后院核对管道；不必潜入或威胁。",
                    "开场读信、问低语出现的时间，再让队伍选调查方法。尚未核验的受困者情况不在公开开场中直接揭晓。",
                ],
            ),
            ScenarioScene(
                scene_id="scene.guesthouse_office",
                title="旅店账房",
                summary="账房里堆着旧账册、欠条与发黄的维修文件。",
                phase="investigation",
                linked_clue_ids=["clue.old_floorplan", "clue.office_ledger"],
                scene_objectives=[
                    SceneObjective(
                        objective_id="objective.office.find_records",
                        text="找到能指向地窖的记录",
                        beat_id="beat.office_records",
                    )
                ],
                keeper_notes=["账房门平时上锁，可说明用途请秦老板陪同，或核对张嫂保留的送货副联；不能因不开锁就锁死核心线索。"],
            ),
            ScenarioScene(
                scene_id="scene.guesthouse_cellar",
                title="封死的地窖门",
                summary="走廊尽头的木门被铁链封住，门槛边有异常磨损与潮湿腥味。",
                phase="investigation",
                linked_clue_ids=["clue.cellar_sigil", "clue.guesthouse_voice_trace"],
                scene_objectives=[
                    SceneObjective(
                        objective_id="objective.cellar.assess_whispers",
                        text="核对门槛标记与回应，决定安全接近的方法",
                        beat_id="beat.cellar_entry",
                    )
                ],
                keeper_notes=[
                    "门内煤架不稳，强拆有坍塌风险；可先说话确认回应、请维修人员支撑，或从后院管道联络。危险处置、SAN 与伤势均需 Keeper 单独裁定。",
                    "门槛旧印记是维修工标出的通风方向，不是已证实的仪式；不因发现它自动让任何调查员心神不宁。",
                ],
            ),
            ScenarioScene(
                scene_id="scene.guesthouse_service_yard", title="旅店后院的传声管",
                summary="雨棚下堆着空煤筐，墙角留着一截旧传声管。管口有雨水，靠近时能听见断续的气流。",
                phase="investigation",
                linked_clue_ids=["clue.office_ledger", "clue.cellar_sigil", "clue.guesthouse_voice_trace"],
                scene_objectives=[SceneObjective(
                    objective_id="objective.guesthouse.verify_response",
                    text="从安全位置核对低语来源与对方回应，再决定是否求援",
                    beat_id="beat.guesthouse_crosscheck_voice",
                )],
                keeper_notes=[
                    "张嫂可提供送煤副联和旧管道维修说明，替代进入账房或贴近地窖门。",
                    "敲击与说话是联络办法，不自动代表已救出或对方无伤；若玩家退出，可保留联络记录、请求外援或选择部分结案。",
                ],
            ),
        ],
        clues=[
            ScenarioClue(
                clue_id="clue.old_floorplan",
                title="旅店旧图纸",
                text="旧图纸显示账房后方原本有通往地下储物间的狭窄通道。",
                visibility_scope="kp_only",
                core_clue_flag=True,
                alternate_paths=["经老板同意查看柜台旧图纸", "让张嫂指认后院的旧管道走向"],
                fail_forward_text="图纸模糊时，张嫂仍能指出账房后方通道与后院管口；要花时间等她核对，不因一次失败锁死路线。",
                language_preference=LanguagePreference.ZH_CN,
            ),
            ScenarioClue(
                clue_id="clue.office_ledger",
                title="储物间账本残页",
                text="残页上记着夜间有人额外搬运煤炭，却从未登记地窖钥匙。",
                visibility_scope="kp_only",
                core_clue_flag=True,
                alternate_paths=["在老板陪同下查账本残页", "到后院核对张嫂保留的送煤副联"],
                fail_forward_text="字迹浸湿时仍能比对搬运时段；副联或送货人可补证，代价是等待与暴露调查意图。",
                language_preference=LanguagePreference.ZH_CN,
            ),
            ScenarioClue(
                clue_id="clue.cellar_sigil",
                title="地窖门槛符号",
                text="门槛内侧被反复描摹过一个歪斜的旧印记。",
                visibility_scope="kp_only",
                core_clue_flag=True,
                alternate_paths=["从安全位置查看门槛磨损与标记", "在后院核对张嫂保存的同式管道维修标记"],
                fail_forward_text="即使侦查失败，也会因门槛磨损与异味意识到这里存在关键异常。",
                fail_forward_triggers=[
                    ClueFailForwardTrigger(
                        action_types=["investigate_search"],
                        required_topic="term:spot_hidden",
                        fallback_status="partially_understood",
                        reveal_to="party",
                        assign_to_actor=False,
                        discovered_via="cellar_fail_forward",
                    )
                ],
                language_preference=LanguagePreference.ZH_CN,
            ),
            ScenarioClue(
                clue_id="clue.guesthouse_voice_trace", title="传声管的三短一长回应",
                text="后院管口与地窖门后的声音有相同停顿。问话后出现三短一长的敲击，并传来要求先撑住煤架的短句；声音能回应，不只是不断循环的回声。",
                visibility_scope="kp_only", core_clue_flag=True,
                alternate_paths=["在地窖门外保持距离问话并核对敲击", "从后院传声管联络，再请张嫂核对旧管道结构"],
                fail_forward_text="听不清姓名也能记录有意回应与煤架风险；换位置、等待雨声减弱或请熟悉管道的人协助，不能因一次聆听失败断绝求援。",
                language_preference=LanguagePreference.ZH_CN,
            ),
        ],
        beats=[
            ScenarioBeat(
                beat_id="beat.lobby_pressure",
                title="稳住老板并找到账房线索",
                start_unlocked=True,
                complete_conditions=BeatCondition.model_validate(
                    {"clue_discovered": {"clue_id": "clue.old_floorplan"}}
                ),
                consequences=[
                    BeatConsequence(
                        reveal_scenes=[
                            {"scene_id": "scene.guesthouse_office"},
                            {"scene_id": "scene.guesthouse_service_yard"},
                        ],
                        queue_kp_prompts=[
                            QueueKPPromptConsequence(
                                prompt_text="KP：秦老板看到调查员翻出旧图纸时，应表现出短暂失态。",
                                category="npc_reaction",
                                scene_id="scene.guesthouse_lobby",
                                reason="调查员接近了被隐瞒的地窖线索",
                            )
                        ],
                        mark_scene_objectives_complete=[
                            MarkSceneObjectiveCompleteConsequence(
                                objective_id="objective.lobby.observe_keeper",
                                scene_id="scene.guesthouse_lobby",
                            )
                        ],
                    )
                ],
            ),
            ScenarioBeat(
                beat_id="beat.office_records",
                title="核对账房记录",
                unlock_conditions=BeatCondition.model_validate(
                    {
                        "all_of": [
                            {
                                "beat_status_is": {
                                    "beat_id": "beat.lobby_pressure",
                                    "status": "completed",
                                }
                            },
                            {"current_scene_in": {"scene_ids": ["scene.guesthouse_office", "scene.guesthouse_service_yard"]}},
                        ]
                    }
                ),
                complete_conditions=BeatCondition.model_validate(
                    {"clue_discovered": {"clue_id": "clue.office_ledger"}}
                ),
                consequences=[
                    BeatConsequence(
                        reveal_scenes=[{"scene_id": "scene.guesthouse_cellar"}],
                        npc_attitude_updates=[
                            UpdateNPCAttitudeConsequence(
                                npc_id="npc.innkeeper",
                                attitude="defensive",
                                note="老板开始刻意遮掩与地窖有关的话题。",
                            )
                        ],
                        queue_kp_prompts=[
                            QueueKPPromptConsequence(
                                prompt_text="KP：若调查员提到地窖，秦老板应先否认，再含糊改口。",
                                category="npc_reaction",
                                scene_id="scene.guesthouse_office",
                                reason="账房记录暴露了老板的隐瞒",
                            )
                        ],
                        mark_scene_objectives_complete=[
                            MarkSceneObjectiveCompleteConsequence(
                                objective_id="objective.office.find_records",
                                scene_id="scene.guesthouse_office",
                            )
                        ],
                    )
                ],
            ),
            ScenarioBeat(
                beat_id="beat.cellar_entry",
                title="检查封死的地窖门",
                optional_clues=["clue.cellar_sigil"],
                unlock_conditions=BeatCondition.model_validate(
                    {
                        "all_of": [
                            {
                                "beat_status_is": {
                                    "beat_id": "beat.office_records",
                                    "status": "completed",
                                }
                            },
                            {"current_scene_in": {"scene_ids": ["scene.guesthouse_cellar", "scene.guesthouse_service_yard"]}},
                        ]
                    }
                ),
                complete_conditions=BeatCondition.model_validate(
                    {"clue_discovered": {"clue_id": "clue.cellar_sigil"}}
                ),
                consequences=[
                    BeatConsequence(
                        queue_kp_prompts=[
                            QueueKPPromptConsequence(
                                prompt_text="KP：地窖低语可能触发理智检定，请人工确认是否需要立即审阅。",
                                category="sanity_review",
                                scene_id="scene.guesthouse_cellar",
                                reason="核心线索伴随明显精神压力",
                                priority=KeeperPromptPriority.HIGH,
                            )
                        ],
                        mark_scene_objectives_complete=[
                            MarkSceneObjectiveCompleteConsequence(
                                objective_id="objective.cellar.assess_whispers",
                                scene_id="scene.guesthouse_cellar",
                            )
                        ],
                    )
                ],
            ),
            ScenarioBeat(
                beat_id="beat.sanity_review",
                title="裁定地窖低语的理智影响",
                scene_objective="由 Keeper 区分求助、环境危险与未证实的异常；不自动扣 SAN 或添加心理状态",
                unlock_conditions=BeatCondition.model_validate(
                    {
                        "all_of": [
                            {
                                "beat_status_is": {
                                    "beat_id": "beat.cellar_entry",
                                    "status": "completed",
                                }
                            },
                            {"current_scene_in": {"scene_ids": ["scene.guesthouse_cellar", "scene.guesthouse_service_yard"]}},
                        ]
                    }
                ),
            ),
            ScenarioBeat(
                beat_id="beat.guesthouse_crosscheck_voice", title="连起账页、标记与回应",
                scene_objective="核对独立证据，选择安全联络、请求支援或撤离；救援与结案仍由 Keeper 确认。",
                unlock_conditions=BeatCondition.model_validate({
                    "beat_status_is": {"beat_id": "beat.cellar_entry", "status": "completed"},
                }),
                complete_conditions=BeatCondition(all_of=[
                    _verified_investigation_lead("clue.office_ledger"),
                    _verified_investigation_lead("clue.cellar_sigil"),
                    _verified_investigation_lead("clue.guesthouse_voice_trace"),
                ]),
                consequences=[BeatConsequence(mark_scene_objectives_complete=[
                    MarkSceneObjectiveCompleteConsequence(
                        objective_id="objective.guesthouse.verify_response",
                        scene_id="scene.guesthouse_service_yard",
                    ),
                ])],
            ),
        ],
        npcs=[
            ScenarioNPC(
                npc_id="npc.innkeeper",
                name="秦老板",
                role="旅店老板",
                initial_attitude="guarded",
                keeper_notes=[
                    "知道当晚安排魏临维修但未亲见煤架塌落；怕失修责任，先否认有人，再承认安排维修。不能直接替受困者保证安全。",
                    "合理说明救援用途可让他给账页与钥匙，社交成功只是获得合作机会，不抹掉他的恐惧或自动认罪。",
                ],
            ),
            ScenarioNPC(
                npc_id="npc.guesthouse_housekeeper", name="张嫂", role="旅店值夜人",
                initial_attitude="cautious",
                keeper_notes=[
                    "熟悉后院传声管，保留送煤副联；愿协助核对，只说亲见搬运时段，不知道老板隐瞒的全部原因。",
                    "保护住客隐私，不把所有房客登记公开；威胁她时可改找送货人或等待维修支援，不逼成必打战斗。",
                ],
            ),
            ScenarioNPC(
                npc_id="npc.guesthouse_repairer", name="魏临", role="夜间维修工",
                initial_attitude="distressed",
                keeper_notes=[
                    "困在煤架后，能从旧传声管断续说话；只有 Keeper 确认身份或实际救援后才公开相应信息。",
                    "希望先支撑煤架，不能为顺剧情让他自行脱困。NPC 伤势、生死、救援结果都不因发现线索自动写入。",
                ],
            ),
        ],
        conclusions=[
            ScenarioConclusion(
                conclusion_id="conclusion.guesthouse_resolved", title="让低语有了回应",
                outcome=ScenarioConclusionOutcome.RESOLVED,
                public_epilogue="调查员将搬运时段、管道标记与能回答问题的声音连在一起，从安全位置建立了联络。Keeper 按实际行动确认本案的处置与救援结果；登记疑点及旅店失修责任仍需另行核实，不把推测写成认罪。",
                public_follow_up_hook="维修副联留有另一处旧管道的地址，是否继续由下一场公开委托决定。",
                keeper_notes=["按实际救援结果编辑尾声；不自动宣布魏临无伤获救、消除危险、回复 SAN 或判老板有罪。"],
                required_completed_beat_ids=["beat.guesthouse_crosscheck_voice"],
                required_discovered_clue_ids=["clue.office_ledger", "clue.cellar_sigil", "clue.guesthouse_voice_trace"],
                required_current_scene_ids=["scene.guesthouse_cellar", "scene.guesthouse_service_yard", "scene.guesthouse_lobby"],
            ),
            ScenarioConclusion(
                conclusion_id="conclusion.guesthouse_partial", title="在雨棚下等待支援",
                outcome=ScenarioConclusionOutcome.PARTIAL,
                public_epilogue="调查员记录已确认的路线与低语疑点，选择保持距离并请求支援。声音来源、人员情况与旅店责任尚有待核实；这不是已经救出或危险解除的证明。",
                public_follow_up_hook="后续可以请熟悉旧管道的维修人员核验回应，或追查当晚送货副联。",
                keeper_notes=["保留未知事实；等待外援不自动救援，也不因单次失败强制放弃。"],
                required_completed_beat_ids=["beat.lobby_pressure"],
                required_discovered_clue_ids=["clue.old_floorplan"],
            ),
            ScenarioConclusion(
                conclusion_id="conclusion.guesthouse_withdrawal", title="离开低语中的旅店",
                outcome=ScenarioConclusionOutcome.ABANDONED,
                public_epilogue="调查员结束本次委托，保留已经确认的行动与公开记录。旅店的疑点没有因此消失，后续是否回来由新的委托与实际人物状态决定。",
                public_follow_up_hook="旧友仍在等待回信，可在下一场说明已知情况或再次接受调查。",
                keeper_notes=["撤离需要 Keeper 明确确认；不把没人回应、模型失败或检定失败变成自动退场。"],
            ),
        ],
        language_preference=LanguagePreference.ZH_CN,
    )


def whispering_guesthouse_payload() -> dict[str, Any]:
    return build_whispering_guesthouse_scenario().model_dump(mode="json")


def build_midnight_archive_scenario() -> ScenarioScaffold:
    return ScenarioScaffold(
        scenario_id="scenario.midnight_archive",
        title="雨夜档案馆",
        hook="档案馆守夜人声称地下楼梯间在深夜会传来灼热气味与金属摩擦声。",
        starting_location="旧城区档案馆",
        start_scene_id="scene.archive_reading_room",
        tags=["调查", "档案馆", "雨夜", "小型剧本"],
        scenes=[
            ScenarioScene(
                scene_id="scene.archive_reading_room",
                title="阅览室",
                summary="昏黄台灯下摆着未归档的借阅目录，窗外雨声盖住了街道动静。",
                phase="investigation",
                revealed=True,
                linked_clue_ids=["clue.burned_memo"],
                scene_objectives=[
                    SceneObjective(
                        objective_id="objective.archive.review_catalog",
                        text="确认是否有人在档案馆关闭后进入地下区域",
                        beat_id="beat.archive_review_catalog",
                    )
                ],
                keeper_notes=[
                    "主持真相：代理借阅人想销毁市政工程复检的原件，以新卷宗替换旧卷宗。"
                    "他把修复用加热铜筒带入保管区，铜筒却烫伤楼梯并引发烟气。"
                    "声音与热量有可核验的设备来源，不自动等于超自然现象。",
                    "陆先生怕因擅自放行而丢工作；先核对事实与安全再问责任。"
                    "他可带路、提供目录副本，但不会因一次说服就承认没有亲见的毁档行为。",
                    "不要强迫下楼或开战。玩家可从后院请修复师核对设备，也可封闭现场等待支援。"
                    "危险、损伤和 SAN 均由 Keeper 发起并使用确定性检定，不随线索发现自动扣数值。",
                ],
            ),
            ScenarioScene(
                scene_id="scene.archive_basement_stairs",
                title="地下楼梯间",
                summary="楼梯扶手带着异常温热，台阶边缘有像被拖拽过的细碎擦痕。",
                phase="investigation",
                revealed=False,
                linked_clue_ids=["clue.burn_mark", "clue.burned_memo"],
                scene_objectives=[
                    SceneObjective(
                        objective_id="objective.archive.inspect_stairs",
                        text="判断楼梯间异常是否值得立即下探",
                        beat_id="beat.archive_inspect_stairs",
                    )
                ],
                keeper_notes=["若调查员在此停留过久，可引导出压抑与灼热感。"],
            ),
            ScenarioScene(
                scene_id="scene.archive_storage",
                title="地下保管间",
                summary="保管柜前散着两份编号相同的卷宗封面，矮窗外是一条通向后院的检修道。",
                linked_clue_ids=["clue.archive_duplicate_register", "clue.archive_repair_tag"],
                scene_objectives=[SceneObjective(
                    objective_id="objective.archive.compare_originals",
                    text="核对两份卷宗与设备来源，再决定保全哪些可验证材料",
                    beat_id="beat.archive_secure_evidence",
                )],
                keeper_notes=[
                    "卷宗原件记录旧堤工程的复检缺口；替换件删去了签收附页。只在 Keeper 揭示后公开线索全文。",
                    "可从楼梯到达，也可由修复师从后院指明检修道。机械维修可争取更安全或更快的进入，失败不锁死入口。",
                    "先让玩家声明如何避开热筒、封闭烟气或等待支援；不因选中场景就自动治愈、受伤或救援成功。",
                ],
            ),
            ScenarioScene(
                scene_id="scene.archive_repair_shed",
                title="后院检修棚",
                summary="棚下晾着被雨打湿的工具袋，一名修复师正找回登记在领用单上的铜筒。",
                linked_clue_ids=["clue.burn_mark", "clue.archive_repair_tag", "clue.archive_duplicate_register"],
                scene_objectives=[SceneObjective(
                    objective_id="objective.archive.trace_equipment",
                    text="通过领用记录和卷宗副本交叉核验夜间作业",
                    beat_id="beat.archive_secure_evidence",
                )],
                keeper_notes=[
                    "陶简想保住工作与工具，并非自动敌人。他解释铜筒用途、指认编号；不会替玩家决定进入地下。",
                    "他保存卷宗签收附页的压印副本，允许不愿下楼的队伍核对篡改；取得原件或副本均需具体行动与 Keeper 确认。",
                    "若玩家动武，先处理在场关系与冲突；证据仍可从阅览室目录、保管间原件或之后的合法支援取得。",
                ],
            ),
        ],
        clues=[
            ScenarioClue(
                clue_id="clue.burned_memo",
                title="烧焦便笺",
                text="便笺提到地下保管柜被临时加锁，且夜间有人借走了不该外借的卷宗。",
                visibility_scope="kp_only",
                core_clue_flag=True,
                alternate_paths=["核对阅览室借阅目录与陆先生的放行时间", "查看楼梯口夹着的借阅便笺副联"],
                fail_forward_text="搜索失败时，陆先生仍能指出副联存放处；核对会更慢，并让他担心被追责，不自动给出幕后动机。",
                language_preference=LanguagePreference.ZH_CN,
            ),
            ScenarioClue(
                clue_id="clue.burn_mark",
                title="楼梯灼痕",
                text="扶手与台阶交界处有新近灼痕，像是有人拖着滚烫金属物经过。",
                visibility_scope="kp_only",
                core_clue_flag=True,
                alternate_paths=["观察地下楼梯扶手的余温与焦味来源", "在后院请陶简核对工具袋上的焦痕与铜筒编号"],
                fail_forward_text="即使侦查失败，热量与焦味仍提供调查方向；可转向后院核对设备，代价是等待支援与证据受烟气影响的风险。",
                fail_forward_triggers=[
                    ClueFailForwardTrigger(
                        action_types=["investigate_search"],
                        required_topic="term:spot_hidden",
                        fallback_status="partially_understood",
                        reveal_to="actor",
                        assign_to_actor=True,
                        discovered_via="archive_fail_forward",
                    )
                ],
                language_preference=LanguagePreference.ZH_CN,
            ),
            ScenarioClue(
                clue_id="clue.archive_duplicate_register",
                title="两份不同的签收附页",
                text="保管卷宗与检修棚副本的编号相同，签收附页却有一处不同：副本记录了旧堤工程尚未完成的复检，替换件删去了这一栏。",
                visibility_scope=VisibilityScope.KP_ONLY,
                core_clue_flag=True,
                alternate_paths=["比较地下保管间的原件与替换件", "向后院修复师借取签收压印副本并与目录核对"],
                fail_forward_text="图书馆使用失败仍能找出附页格式不一致；陆先生或陶简可提供复本，代价是核验更慢或原件字迹受损，不直接认定谁有罪。",
                language_preference=LanguagePreference.ZH_CN,
            ),
            ScenarioClue(
                clue_id="clue.archive_repair_tag",
                title="铜筒领用与维修单",
                text="铜筒铭牌与维修单编号一致，领用时间早于闭馆；委托栏指向当晚代理借阅人。它能解释楼梯余温，但不能单独证明毁档意图。",
                visibility_scope=VisibilityScope.KP_ONLY,
                core_clue_flag=True,
                alternate_paths=["读取地下铜筒铭牌并核对随附维修单", "由陶简在后院出示领用底单并解释用途"],
                fail_forward_text="机械维修失败不要求强拆热筒；等冷却或从后院底单核对同一编号，花费时间并保留对委托人动机的疑问。",
                language_preference=LanguagePreference.ZH_CN,
            ),
        ],
        beats=[
            ScenarioBeat(
                beat_id="beat.archive_review_catalog",
                title="核对夜间借阅目录",
                start_unlocked=True,
                complete_conditions=BeatCondition.model_validate(
                    {"clue_discovered": {"clue_id": "clue.burned_memo"}}
                ),
                consequences=[
                    BeatConsequence(
                        reveal_scenes=[
                            {"scene_id": "scene.archive_basement_stairs"},
                            {"scene_id": "scene.archive_repair_shed"},
                        ],
                        queue_kp_prompts=[
                            QueueKPPromptConsequence(
                                prompt_text="KP：守夜人提到地下楼梯间时，应明显压低声音并看向走廊尽头。",
                                category="npc_reaction",
                                scene_id="scene.archive_reading_room",
                                reason="阅览室线索让守夜人意识到调查员已接近真相。",
                            )
                        ],
                        mark_scene_objectives_complete=[
                            MarkSceneObjectiveCompleteConsequence(
                                objective_id="objective.archive.review_catalog",
                                scene_id="scene.archive_reading_room",
                            )
                        ],
                    )
                ],
                next_beats=["beat.archive_inspect_stairs"],
            ),
            ScenarioBeat(
                beat_id="beat.archive_inspect_stairs",
                title="检查地下楼梯间",
                optional_clues=["clue.burn_mark"],
                unlock_conditions=BeatCondition.model_validate(
                    {
                        "all_of": [
                            {
                                "beat_status_is": {
                                    "beat_id": "beat.archive_review_catalog",
                                    "status": "completed",
                                }
                            },
                            {"current_scene_in": {"scene_ids": [
                                "scene.archive_basement_stairs", "scene.archive_repair_shed",
                            ]}},
                        ]
                    }
                ),
                complete_conditions=BeatCondition.model_validate(
                    {"clue_discovered": {"clue_id": "clue.burn_mark"}}
                ),
                consequences=[
                    BeatConsequence(
                        reveal_scenes=[
                            {"scene_id": "scene.archive_storage"},
                            {"scene_id": "scene.archive_repair_shed"},
                        ],
                        queue_kp_prompts=[
                            QueueKPPromptConsequence(
                                prompt_text="KP：若调查员继续下探，先确认是否需要追加理智或危险审阅。",
                                category="hazard_review",
                                scene_id="scene.archive_basement_stairs",
                                reason="楼梯间异常带来明确风险与心理压力。",
                            )
                        ],
                        mark_scene_objectives_complete=[
                            MarkSceneObjectiveCompleteConsequence(
                                objective_id="objective.archive.inspect_stairs",
                                scene_id="scene.archive_basement_stairs",
                            )
                        ],
                    )
                ],
            ),
            ScenarioBeat(
                beat_id="beat.archive_decide_descent",
                title="决定是否继续下探",
                scene_objective="决定是立即下楼、呼叫支援，还是先稳住情绪。",
                unlock_conditions=BeatCondition.model_validate(
                    {
                        "all_of": [
                            {
                                "beat_status_is": {
                                    "beat_id": "beat.archive_inspect_stairs",
                                    "status": "completed",
                                }
                            },
                            {"current_scene_in": {"scene_ids": [
                                "scene.archive_basement_stairs", "scene.archive_repair_shed",
                            ]}},
                        ]
                    }
                ),
                complete_conditions=BeatCondition.model_validate({
                    "current_scene_in": {"scene_ids": ["scene.archive_storage", "scene.archive_repair_shed"]}
                }),
            ),
            ScenarioBeat(
                beat_id="beat.archive_secure_evidence",
                title="交叉核验卷宗与铜筒来源",
                unlock_conditions=BeatCondition.model_validate({
                    "beat_status_is": {"beat_id": "beat.archive_inspect_stairs", "status": "completed"}
                }),
                complete_conditions=BeatCondition(all_of=[
                    _verified_investigation_lead("clue.archive_duplicate_register"),
                    _verified_investigation_lead("clue.archive_repair_tag"),
                ]),
                consequences=[BeatConsequence(mark_scene_objectives_complete=[
                    MarkSceneObjectiveCompleteConsequence(
                        objective_id="objective.archive.compare_originals", scene_id="scene.archive_storage",
                    ),
                    MarkSceneObjectiveCompleteConsequence(
                        objective_id="objective.archive.trace_equipment", scene_id="scene.archive_repair_shed",
                    ),
                ])],
            ),
        ],
        npcs=[
            ScenarioNPC(
                npc_id="npc.archivist",
                name="守夜人陆先生",
                role="档案馆守夜人",
                initial_attitude="nervous",
                keeper_notes=[
                    "他亲见代理借阅人在闭馆后进入，但没有亲见毁档；不要把怀疑说成证词。",
                    "他先回避擅自放行，安全得到照顾后可以提供副联与目录，不会自愿独自下楼。",
                ],
            ),
            ScenarioNPC(
                npc_id="npc.archive_restorer", name="陶简", role="临时文书修复师",
                initial_attitude="wary",
                keeper_notes=[
                    "他接受代理借阅人的维修委托，起初以为只是烘干受潮文件；发现签收栏不同后留下压印副本。",
                    "愿意核对设备和副本，但不会替玩家承担危险或因讨好就交出所有工具。拒绝合作时保管间仍有另一套可核验记录。",
                ],
            ),
        ],
        conclusions=[
            ScenarioConclusion(
                conclusion_id="conclusion.archive_resolved", title="雨停前的原件",
                outcome=ScenarioConclusionOutcome.RESOLVED,
                public_epilogue="调查员把借阅目录、签收附页与铜筒维修单交叉核对，保全了可以再次检验的证据。档案馆停止本夜作业，记录中的差异与设备来源已查清；责任认定仍需后续调查。",
                public_follow_up_hook="签收附页上的旧堤复检编号可引向河岸工程档案；Keeper 可在幕间成长后确认下一案。",
                keeper_notes=["结案不自动认定代理人有罪，不自动熄灭设备、治疗伤势或公开尚未发现的真相。按实际行动编辑尾声。"],
                required_completed_beat_ids=["beat.archive_secure_evidence"],
                required_discovered_clue_ids=["clue.archive_duplicate_register", "clue.archive_repair_tag"],
                required_current_scene_ids=["scene.archive_storage", "scene.archive_repair_shed"],
            ),
            ScenarioConclusion(
                conclusion_id="conclusion.archive_partial", title="封馆待查",
                outcome=ScenarioConclusionOutcome.PARTIAL,
                public_epilogue="调查员记录了夜间借阅与楼梯异常，选择先封闭现场等待支援。设备来源或卷宗差异仍有未核实之处，本案以保留疑点的方式暂时收束。",
                public_follow_up_hook="馆方等待重新核对借阅单与签收附页，未决线索可保留到下一场。",
                keeper_notes=["不得从部分结案推断真相已公开、原件完整或现场危险已经消除。"],
                required_completed_beat_ids=["beat.archive_inspect_stairs"],
                required_discovered_clue_ids=["clue.burn_mark"],
            ),
            ScenarioConclusion(
                conclusion_id="conclusion.archive_withdrawal", title="带着疑问离馆",
                outcome=ScenarioConclusionOutcome.ABANDONED,
                public_epilogue="调查员离开档案馆，保留已经确认的行动与可见记录，没有对尚未查明的原因作出结论。本次委托由 Keeper 明确确认暂告结束。",
                public_follow_up_hook="是否返回档案馆取决于下一场的人物状态与新的公开委托。",
                keeper_notes=["只能由 Keeper 结合实际行动选择，不由超时、模型失联或失败检定自动触发。"],
            ),
        ],
        language_preference=LanguagePreference.ZH_CN,
    )


def midnight_archive_payload() -> dict[str, Any]:
    return build_midnight_archive_scenario().model_dump(mode="json")


def build_blackout_clinic_scenario() -> ScenarioScaffold:
    return ScenarioScaffold(
        scenario_id="scenario.blackout_clinic",
        title="停电诊所的冷光",
        hook="深夜停电后，一家私人诊所的备用电灯忽明忽暗，护士坚称病历室里传出过金属碰撞声。",
        starting_location="河岸私立诊所",
        start_scene_id="scene.clinic_reception",
        tags=["调查", "诊所", "停电", "小型剧本"],
        scenes=[
            ScenarioScene(
                scene_id="scene.clinic_reception",
                title="诊所前台",
                summary="前台台灯靠备用电池勉强亮着，潮湿空气里混着消毒水和焦味。",
                phase="investigation",
                revealed=True,
                linked_clue_ids=["clue.intake_log"],
                scene_objectives=[
                    SceneObjective(
                        objective_id="objective.clinic.review_intake",
                        text="确认停电前最后接触病历室的人是谁",
                        beat_id="beat.clinic_review_intake",
                    )
                ],
                keeper_notes=[
                    "主持真相：管理人趁停电要求把含违规收费记录的封箱改送私人仓库；临时护工只负责移柜，并未亲见销毁。"
                    "老旧备用线路接入移动柜充电器后过载，冷光来自应急灯，不能仅凭异响认定超自然事件。",
                    "许护士怕患者身份与病历被公开，愿意提供去标识的时间、封箱编号与交接流程，不会因社交成功交出诊断详情。",
                    "调查可沿病历柜封条，或沿机房维修单与护工保留的副联推进；患者照护、送电与设备操作不由发现线索自动完成。",
                ],
            ),
            ScenarioScene(
                scene_id="scene.clinic_records",
                title="病历室",
                summary="金属档案柜半开着，冷白应急灯照出地上拖拽留下的浅痕。",
                phase="investigation",
                revealed=False,
                linked_clue_ids=["clue.cabinet_key", "clue.clinic_transfer_ledger"],
                scene_objectives=[
                    SceneObjective(
                        objective_id="objective.clinic.inspect_records",
                        text="决定是先核对病历柜，还是先稳住惊慌的护士",
                        beat_id="beat.clinic_inspect_records",
                    )
                ],
                keeper_notes=[
                    "许护士可陪同查封条和移柜编号，不要求读取患者身份、诊断或个人档案。钥匙须在玩家提出查找或借用后由 Keeper 明确交付。",
                    "强开柜门可能损坏封条或引来工作人员，但未授权的患者资料仍不作为公开线索。钥匙丢失时仍有移柜副联可核对。",
                ],
            ),
            ScenarioScene(
                scene_id="scene.clinic_service_yard", title="机房外侧",
                summary="应急灯把维修架上的旧线路图照得发白，电工正把未接电的充电器挪出雨水。",
                linked_clue_ids=["clue.clinic_power_work_order", "clue.clinic_transfer_ledger"],
                scene_objectives=[SceneObjective(
                    objective_id="objective.clinic.trace_power",
                    text="不擅自送电，先核对维修单与移动柜领用记录",
                    beat_id="beat.clinic_inspect_records",
                )],
                keeper_notes=[
                    "唐芸可说明过载风险与维修单时间，不能仅凭线路故障指认毁档者。调查员也可只读取编号，不触碰带电设备。",
                    "机械维修或电气维修失败仍可从纸质维修单、领用抄页与护工证言核对；代价是等待电工或记录不完整，不自动恢复供电。",
                ],
            ),
            ScenarioScene(
                scene_id="scene.clinic_observation", title="观察室外廊",
                summary="外廊的长椅旁停着一辆封箱推车，临时护工正在等护士确认下一次交接。",
                linked_clue_ids=["clue.clinic_handover_receipt", "clue.clinic_transfer_ledger"],
                scene_objectives=[SceneObjective(
                    objective_id="objective.clinic.crosscheck_custody",
                    text="核对封箱编号、送达地点与停电时序，再决定如何保全记录",
                    beat_id="beat.clinic_crosscheck_transfer",
                )],
                keeper_notes=[
                    "患者仍由诊所工作人员照护；进入外廊不等于患者已被救治或危险解除。可在护士陪同下核对去标识的交接副联。",
                    "老余保留了第一版交接地点，后来被口头要求改送私人仓库；他不清楚箱内具体病历，也没有亲见管理人销毁记录。",
                ],
            ),
        ],
        clues=[
            ScenarioClue(
                clue_id="clue.intake_log",
                title="夜班登记簿",
                text="登记簿显示停电前最后进入病历室的是一名临时护工。",
                visibility_scope="kp_only",
                core_clue_flag=True,
                alternate_paths=["向许护士核对去标识的夜班进出记录", "请临时护工说明移柜任务并核对自己的签入副联"],
                fail_forward_text="图书馆使用或说服失败仍可获得移柜的大致时间与护工身份；核验更慢或需护士陪同，不公开患者诊断，也不把最后进门当作犯罪证明。",
                language_preference=LanguagePreference.ZH_CN,
            ),
            ScenarioClue(
                clue_id="clue.cabinet_key",
                title="病历柜钥匙",
                text="病历柜背后挂着备用钥匙；许护士也可在核对权限与用途后出借值班钥匙。取得钥匙不代表获准公开患者资料。",
                visibility_scope="kp_only",
                language_preference=LanguagePreference.ZH_CN,
            ),
            ScenarioClue(
                clue_id="clue.clinic_transfer_ledger", title="移柜登记抄页",
                text="抄页只保留移动柜编号与时间：同一封箱在停电前登记去院内资料室，停电后的交接栏却改为院外仓库。没有患者姓名或诊断。",
                visibility_scope=VisibilityScope.KP_ONLY, core_clue_flag=True,
                alternate_paths=["在病历室核对封条编号与去标识的移柜登记", "在机房领用抄页或外廊护工副联核对同一移动柜编号"],
                fail_forward_text="搜索失败可先发现交接栏被改写的痕迹，再请护士或护工取副联；代价是等待与不完整时序，不强迫开柜或泄露患者信息。",
                language_preference=LanguagePreference.ZH_CN,
            ),
            ScenarioClue(
                clue_id="clue.clinic_power_work_order", title="备用线路维修单",
                text="维修单显示备用线路原供应急照明，移动柜充电器在停电前被接入同一回路。记录能解释过载与冷光，但不能单独证明停电是故意制造的。",
                visibility_scope=VisibilityScope.KP_ONLY, core_clue_flag=True,
                alternate_paths=["请机房电工核对纸质维修单与未接电的充电器编号", "由护士提供前台维修单副本，再与病历室移柜时间核对"],
                fail_forward_text="电气维修失败仍能读出维修单时间和设备编号，可等电工解释；花费时间、不完整说明或证据受潮是代价，不自动触电、恢复供电或消除危险。",
                language_preference=LanguagePreference.ZH_CN,
            ),
            ScenarioClue(
                clue_id="clue.clinic_handover_receipt", title="封箱交接副联",
                text="副联上的封箱编号与移柜登记一致，第一版目的地为院内资料室；随后附上改送私人仓库的手写便条，尚无合法接收方签字。",
                visibility_scope=VisibilityScope.KP_ONLY, core_clue_flag=True,
                alternate_paths=["在观察室外廊请护工出示自己保留的交接副联", "请护士从前台封箱登记复本核对接收方与更改目的地的便条"],
                fail_forward_text="社交失败不会抹去交接副本，可由护士陪同核对或回前台取复本；代价是护工更谨慎或需等待，不自动交出整箱病历。",
                language_preference=LanguagePreference.ZH_CN,
            ),
        ],
        beats=[
            ScenarioBeat(
                beat_id="beat.clinic_review_intake",
                title="核对夜班登记",
                start_unlocked=True,
                complete_conditions=BeatCondition.model_validate(
                    {"clue_discovered": {"clue_id": "clue.intake_log"}}
                ),
                consequences=[
                    BeatConsequence(
                        reveal_scenes=[
                            {"scene_id": "scene.clinic_records"},
                            {"scene_id": "scene.clinic_service_yard"},
                        ],
                        queue_kp_prompts=[
                            QueueKPPromptConsequence(
                                prompt_text="KP：护士提到病历室时应立即打断自己，并催调查员先别开门。",
                                category="npc_pressure",
                                scene_id="scene.clinic_reception",
                                priority=KeeperPromptPriority.HIGH,
                                reason="护士担心患者隐私与不明交接；先问时间、编号与陪同权限，不擅自开柜。",
                            )
                        ],
                        mark_scene_objectives_complete=[
                            MarkSceneObjectiveCompleteConsequence(
                                objective_id="objective.clinic.review_intake",
                                scene_id="scene.clinic_reception",
                            )
                        ],
                    )
                ],
                next_beats=["beat.clinic_inspect_records"],
            ),
            ScenarioBeat(
                beat_id="beat.clinic_inspect_records",
                title="检查病历室",
                unlock_conditions=BeatCondition.model_validate(
                    {
                        "all_of": [
                            {
                                "beat_status_is": {
                                    "beat_id": "beat.clinic_review_intake",
                                    "status": "completed",
                                }
                            },
                            {"current_scene_in": {"scene_ids": [
                                "scene.clinic_records", "scene.clinic_service_yard",
                            ]}},
                        ]
                    }
                ),
                scene_objective="核对去标识的移柜记录与维修单；可走病历室封条或机房纸质记录，不必借钥匙或读取诊断。",
                complete_conditions=BeatCondition.model_validate({"any_of": [
                    {"clue_discovered": {"clue_id": "clue.cabinet_key"}},
                    {"clue_discovered": {"clue_id": "clue.clinic_power_work_order"}},
                ]}),
                consequences=[BeatConsequence(
                    reveal_scenes=[{"scene_id": "scene.clinic_observation"}],
                    queue_kp_prompts=[QueueKPPromptConsequence(
                        prompt_text="KP：核对照护与电气风险；不因拿到钥匙或维修单就自动送电、治愈患者或扣减 SAN。",
                        category="hazard", scene_id="scene.clinic_service_yard",
                        priority=KeeperPromptPriority.HIGH,
                        reason="是否靠近设备、等待工作人员或暂停交接应先由玩家说明，再由 Keeper 裁定。",
                    )],
                    mark_scene_objectives_complete=[
                        MarkSceneObjectiveCompleteConsequence(
                            objective_id="objective.clinic.inspect_records", scene_id="scene.clinic_records",
                        ),
                        MarkSceneObjectiveCompleteConsequence(
                            objective_id="objective.clinic.trace_power", scene_id="scene.clinic_service_yard",
                        ),
                    ],
                )],
            ),
            ScenarioBeat(
                beat_id="beat.clinic_crosscheck_transfer", title="交叉核验移柜、线路与交接",
                unlock_conditions=BeatCondition.model_validate({
                    "beat_status_is": {"beat_id": "beat.clinic_inspect_records", "status": "completed"}
                }),
                complete_conditions=BeatCondition(all_of=[
                    _verified_investigation_lead("clue.clinic_transfer_ledger"),
                    _verified_investigation_lead("clue.clinic_power_work_order"),
                    _verified_investigation_lead("clue.clinic_handover_receipt"),
                ]),
                consequences=[BeatConsequence(mark_scene_objectives_complete=[
                    MarkSceneObjectiveCompleteConsequence(
                        objective_id="objective.clinic.crosscheck_custody", scene_id="scene.clinic_observation",
                    )
                ])],
            ),
        ],
        npcs=[
            ScenarioNPC(
                npc_id="npc.clinic_nurse",
                name="许护士",
                role="夜班护士",
                initial_attitude="anxious",
                keeper_notes=[
                    "她知道移柜但不知管理人要掩盖违规收费；保护患者资料是底线，愿意陪同核对去标识记录，不因一次魅惑放弃隐私。",
                    "惊慌不等于有罪或失去判断；合理解释用途、保全封条可获得配合，威胁则让她要求主管或其他见证人在场。",
                ],
            ),
            ScenarioNPC(
                npc_id="npc.clinic_orderly", name="老余", role="临时护工", initial_attitude="guarded",
                keeper_notes=[
                    "只执行移柜任务，收到两版交接地点后留下第一版副联；没有亲见销毁，不能替管理人承认动机。",
                    "怕被当成失窃者，但愿在护士见证下核对编号。被逼迫时仍可改查前台复本，不把冲突变成必打战斗。",
                ],
            ),
            ScenarioNPC(
                npc_id="npc.clinic_technician", name="唐芸", role="夜间维修电工", initial_attitude="cautious",
                keeper_notes=[
                    "希望设备不被乱动，会提供维修单与线路用途；不能仅凭过载推断谁有罪，也不会为讨好调查员冒险送电。",
                    "无合适技能的调查员也可等她陪同核对纸质编号，不需要强制检定才继续。",
                ],
            ),
        ],
        conclusions=[
            ScenarioConclusion(
                conclusion_id="conclusion.clinic_resolved", title="照回登记簿",
                outcome=ScenarioConclusionOutcome.RESOLVED,
                public_epilogue="调查员核对了移柜编号、备用线路维修单与交接副联，保全了可再次检验的材料。未经核实的交接暂缓，目的地变化与过载时序已被记录；患者情况与责任认定仍由相应人员继续处理。",
                public_follow_up_hook="私人仓库便条上只有代收地点与日期，可在下一案核对承运方，不携带患者诊断或身份。",
                keeper_notes=["按实际行动编辑尾声；完整结案不自动治愈、恢复供电、判人有罪或公开整箱病历。"],
                required_completed_beat_ids=["beat.clinic_crosscheck_transfer"],
                required_discovered_clue_ids=[
                    "clue.clinic_transfer_ledger", "clue.clinic_power_work_order", "clue.clinic_handover_receipt",
                ],
                required_current_scene_ids=[
                    "scene.clinic_records", "scene.clinic_service_yard", "scene.clinic_observation",
                ],
            ),
            ScenarioConclusion(
                conclusion_id="conclusion.clinic_partial", title="守住前台",
                outcome=ScenarioConclusionOutcome.PARTIAL,
                public_epilogue="调查员记录了夜班进出与尚未核实的移柜情况，选择先维持现场边界并等待工作人员处理。线路原因与接收方仍有疑点，本案暂时收束，不把推测写成事实。",
                public_follow_up_hook="封箱编号与接收方仍待核验，可在后续取得去标识的正规副本。",
                keeper_notes=["部分结案不保证患者安全、证据完整或危险解除；不得未经确认公开病历。"],
                required_completed_beat_ids=["beat.clinic_review_intake"],
                required_discovered_clue_ids=["clue.intake_log"],
            ),
            ScenarioConclusion(
                conclusion_id="conclusion.clinic_withdrawal", title="在停电夜撤离",
                outcome=ScenarioConclusionOutcome.ABANDONED,
                public_epilogue="调查员退出本次委托，保留已经确认的行动与公开记录。诊所未解的问题仍在；Keeper 结合实际选择确认本场结束，不自动替调查员救治、夺取病历或决定责任。",
                public_follow_up_hook="是否再次接受调查由下一场的公开委托与人物状态决定。",
                keeper_notes=["不因失败检定、无人回应或模型不可用自动撤离；仍需明确人工确认。"],
            ),
        ],
        language_preference=LanguagePreference.ZH_CN,
    )


def blackout_clinic_payload() -> dict[str, Any]:
    return build_blackout_clinic_scenario().model_dump(mode="json")


def _verified_investigation_lead(*clue_ids: str) -> BeatCondition:
    # Partial hints leave investigation open without proving later plot facts.
    return BeatCondition(any_of=[
        BeatCondition(clue_state=ClueStateCondition(clue_id=clue_id, state=state))
        for clue_id in clue_ids
        for state in (ClueProgressState.DISCOVERED, ClueProgressState.PRIVATE_TO_ACTOR,
                      ClueProgressState.SHARED_WITH_PARTY)
    ])


def build_fog_harbor_bells_scenario() -> ScenarioScaffold:
    """Build the playable, review-gated Fog Harbor demo scenario."""

    return ScenarioScaffold(
        scenario_id="scenario.fog_harbor_bells",
        title="雾港钟声",
        hook=(
            "雾港镇停摆二十年的旧钟连续三夜在退潮时鸣响。第三夜后，"
            "灯塔守夜人林守潮失踪，调查员必须在下一次退潮前查清钟声与失踪的关系。"
        ),
        starting_location="雾港码头",
        start_scene_id="scene.fog_harbor_dock",
        tags=["调查", "海雾", "钟声", "失踪", "人工审查 Demo"],
        scenes=[
            ScenarioScene(
                scene_id="scene.fog_harbor_dock",
                title="雾港码头",
                summary=(
                    "傍晚六点，末班渡船刚刚离岸。潮水正在退去，湿石阶上只剩半串"
                    "朝镇内延伸的脚印；远处没有钟锤的旧钟楼传来一声沉闷余响。"
                ),
                revealed=True,
                linked_clue_ids=[
                    "clue.fog_harbor_footprints",
                    "clue.fog_harbor_unsent_message",
                ],
                scene_objectives=[
                    SceneObjective(
                        objective_id="objective.fog_harbor.choose_first_lead",
                        text="选择追查潮湿脚印，或寻找最后见过林守潮的人",
                        beat_id="beat.fog_harbor_arrival",
                    )
                ],
                keeper_notes=[
                    "失败也给出脚印朝镇内延伸这一核心事实；成功只增加鞋纹、速度或安全位置。",
                    "若有人打听林守潮的信，可让巡夜邮差沈青在码头收班。首晚六点到七点可请他向对岸查件；"
                    "等回音时不妨先去旅店。错过末班也能在柜台找信。"
                ],
            ),
            ScenarioScene(
                scene_id="scene.fog_harbor_inn",
                title="潮线旅店公共厅",
                revealed=True,
                summary=(
                    "旅店公共厅里仍留着第三夜的座位痕迹。夜班柜员守着柜台，"
                    "愿意先核对时间和可验证的来客记录。"
                ),
                linked_clue_ids=[
                    "clue.fog_harbor_unsent_message",
                    "clue.fog_harbor_missing_ledger_page",
                ],
                scene_objectives=[
                    SceneObjective(
                        objective_id="objective.fog_harbor.question_alan",
                        text="核对阿岚关于第三夜的证言与旅店记录",
                        beat_id="beat.fog_harbor_witness",
                    )
                ],
                keeper_notes=[
                    "阿岚先报时间再说人；她不会主动承认自己锁起过缺页账册。",
                    "核对林守潮的留言后，Keeper 可安排巡夜邮差沈青到公共厅见面；他愿意协查时再登记。"
                    "若不等他，玩家照常检查复写纸或追问阿岚。",
                ],
            ),
            ScenarioScene(
                scene_id="scene.fog_harbor_bell_tower",
                title="旧钟楼外侧广场",
                revealed=True,
                summary=(
                    "封闭多年的钟楼俯瞰退潮海湾，外侧广场可供走访，后门朝向礁岸。"
                    "通往楼内的入口仍需调查，不能把抵达广场当作进入机械层。"
                ),
                linked_clue_ids=[
                    "clue.fog_harbor_footprints",
                    "clue.fog_harbor_missing_ledger_page",
                ],
                scene_objectives=[
                    SceneObjective(
                        objective_id="objective.fog_harbor.connect_evidence",
                        text="把码头、旅店与钟楼的两条独立证据连接起来",
                        beat_id="beat.fog_harbor_contradiction",
                    )
                ],
                keeper_notes=[
                    "近看可发现门槛异常干燥，锁芯周围结着新鲜盐晶；只开放可验证的声源与物证，不直接揭示林守潮的位置或搬运者身份。",
                    "公共厅与钟楼外侧均可在开场走访，可分组调查，不要求先找脚印再访旅店；机械层与潮洞仍需核对线索或由 Keeper 单独确认进入。",
                    "可用短信和账册核对时间，也可把后门鞋印和账册压痕交叉核对。两份记录核实后才开放机械层；物证不等于阿岚已经作证。",
                ],
            ),
            ScenarioScene(
                scene_id="scene.fog_harbor_tower_mechanism",
                title="旧钟楼机械层",
                summary=(
                    "窄楼梯通向停摆钟锤旁的平台，传动杆上覆着盐霜。"
                    "墙边有一面难辨的刻度盘；装置的连接方式与用途仍需近距离检查。"
                ),
                revealed=False,
                linked_clue_ids=[
                    "clue.fog_harbor_tide_mechanism",
                    "clue.fog_harbor_cave_signal",
                ],
                scene_objectives=[
                    SceneObjective(
                        objective_id="objective.fog_harbor.decode_mechanism",
                        text="确认钟声、钢索与最低潮窗口之间的关系",
                        beat_id="beat.fog_harbor_tower_mechanism",
                    )
                ],
                keeper_notes=[
                    "机械不是超自然装置；有人用它在雾中向潮洞传递撤离信号。",
                    "实际检查可核验新铜销、通往礁岸的钢索与最低潮前二十分钟的刻度关系；"
                    "这些细节不能仅通过地点介绍取得，仍需按调查行动裁定线索。",
                ],
            ),
            ScenarioScene(
                scene_id="scene.fog_harbor_tide_cave",
                title="退潮潮洞",
                summary=(
                    "礁岸下的潮洞在退潮时露出一段湿滑入口。海浪回声掩住深处动静，"
                    "小艇的轮廓时隐时现；洞内状况与安全路线仍待现场探查。"
                ),
                phase="finale",
                revealed=False,
                linked_clue_ids=[
                    "clue.fog_harbor_cave_signal",
                    "clue.fog_harbor_smuggling_manifest",
                ],
                scene_objectives=[
                    SceneObjective(
                        objective_id="objective.fog_harbor.rescue_lin",
                        text="在涨潮前找到林守潮并确认其状态",
                        beat_id="beat.fog_harbor_rescue",
                    ),
                    SceneObjective(
                        objective_id="objective.fog_harbor.secure_evidence",
                        text="取得能独立证明秘密搬运链的公开证据",
                        beat_id="beat.fog_harbor_smuggling_evidence",
                    ),
                ],
                keeper_notes=[
                    "林守潮因拒绝继续协助搬运而被困；完整名单只存在于货签夹层中。",
                    "实际靠近后可检查受潮货签与仍有余温的信号灯；三短一长的敲击须通过现场探查核验，"
                    "不能从地点介绍直接宣布已找到失踪者或完成救援。",
                ],
            ),
        ],
        clues=[
            ScenarioClue(
                clue_id="clue.fog_harbor_footprints",
                title="半串潮湿脚印",
                text=(
                    "码头与钟楼后门的鞋印纹路相同，却在一处不可能自然干燥的门槛前中断。"
                ),
                visibility_scope=VisibilityScope.KP_ONLY,
                core_clue_flag=True,
                alternate_paths=["等待潮水退去显出同纹路鞋印", "向周伯核对钟楼后门路线"],
                fail_forward_text=(
                    "即使侦查失败，退去的潮水也会显出同纹路鞋印；代价是退潮压力推进。"
                ),
                language_preference=LanguagePreference.ZH_CN,
            ),
            ScenarioClue(
                clue_id="clue.fog_harbor_unsent_message",
                title="未寄出的短信",
                text=(
                    "林守潮留下的短信提到第三声钟响与退潮时刻，并要求收信人核对旅店记录。"
                ),
                visibility_scope=VisibilityScope.KP_ONLY,
                core_clue_flag=True,
                alternate_paths=["检查旅店柜台", "询问巡夜邮差沈青的送信记录"],
                fail_forward_text=(
                    "若调查员忽略柜台，沈青会主动提起未送达的信，但仍隐瞒自己走过的路线。"
                ),
                language_preference=LanguagePreference.ZH_CN,
            ),
            ScenarioClue(
                clue_id="clue.fog_harbor_missing_ledger_page",
                title="第三夜账册缺页",
                text=(
                    "旅店账册第三夜的登记页被刻意撕去，蓝色复写纸仍留下午夜后来客的压痕。"
                ),
                visibility_scope=VisibilityScope.KP_ONLY,
                core_clue_flag=True,
                alternate_paths=["检查蓝色复写纸压痕", "用阿岚的时间证言交叉核对来客", "经沈青同意，请他比对自己的交接记录"],
                fail_forward_text=(
                    "若没有发现压痕，阿岚在持续追问下会承认自己锁起过缺页账册。"
                ),
                language_preference=LanguagePreference.ZH_CN,
            ),
            ScenarioClue(
                clue_id="clue.fog_harbor_tide_mechanism",
                title="钟锤下的退潮刻度",
                text=(
                    "钟楼传动杆上的新铜销连接礁岸钢索，刻度把第三声钟响固定在"
                    "最低潮前二十分钟，证明钟声是人为信号。"
                ),
                visibility_scope=VisibilityScope.KP_ONLY,
                core_clue_flag=True,
                alternate_paths=["检查传动杆磨损", "请周伯解释旧钟楼的维护刻度"],
                fail_forward_text=(
                    "即使机械维修检定失败，下一次海风仍会拉紧钢索并带动刻度盘；"
                    "代价是调查员失去一部分安全退潮时间。"
                ),
                language_preference=LanguagePreference.ZH_CN,
            ),
            ScenarioClue(
                clue_id="clue.fog_harbor_cave_signal",
                title="潮洞中的三短一长",
                text=(
                    "礁岸潮洞先传出三短一长的敲击；听见外面的回应后，洞内又敲了一轮。"
                    "那里有人能规律应答，不只是海浪的回声。要确认是谁、状况如何，仍须接近核对。"
                ),
                visibility_scope=VisibilityScope.KP_ONLY,
                core_clue_flag=True,
                alternate_paths=["沿钢索追到礁岸", "在最低潮时倾听洞内回声"],
                fail_forward_text=(
                    "若聆听或导航失败，林守潮会在下一次浪隙点亮信号灯；"
                    "调查员仍能定位潮洞，但涨潮压力立即升级。"
                ),
                language_preference=LanguagePreference.ZH_CN,
            ),
            ScenarioClue(
                clue_id="clue.fog_harbor_smuggling_manifest",
                title="受潮货签夹层",
                text=(
                    "小艇货签夹层保存着旅店登记缩写、搬运日期与收货暗号，"
                    "能把账册缺页、钟声信号和秘密搬运链连接成可公开核验的证据。"
                ),
                visibility_scope=VisibilityScope.KP_ONLY,
                core_clue_flag=True,
                alternate_paths=["拆开受潮货签", "请林守潮指出用于记账的暗号"],
                fail_forward_text=(
                    "若会计或侦查失败，林守潮会指出货签夹层；证据仍可取得，"
                    "但一部分字迹被海水毁坏，后续追责范围缩小。"
                ),
                language_preference=LanguagePreference.ZH_CN,
            ),
        ],
        beats=[
            ScenarioBeat(
                beat_id="beat.fog_harbor_arrival",
                title="雾中抵达",
                start_unlocked=True,
                complete_conditions=_verified_investigation_lead(
                    "clue.fog_harbor_footprints", "clue.fog_harbor_unsent_message",
                ),
                consequences=[
                    BeatConsequence(
                        reveal_scenes=[{"scene_id": "scene.fog_harbor_inn"}],
                        mark_scene_objectives_complete=[
                            MarkSceneObjectiveCompleteConsequence(
                                objective_id="objective.fog_harbor.choose_first_lead",
                                scene_id="scene.fog_harbor_dock",
                            )
                        ],
                    )
                ],
                next_beats=["beat.fog_harbor_witness"],
            ),
            ScenarioBeat(
                beat_id="beat.fog_harbor_witness",
                title="核对最后目击证言",
                unlock_conditions=BeatCondition.model_validate(
                    {
                        "beat_status_is": {
                            "beat_id": "beat.fog_harbor_arrival",
                            "status": "completed",
                        }
                    }
                ),
                complete_conditions=_verified_investigation_lead("clue.fog_harbor_unsent_message"),
                consequences=[
                    BeatConsequence(
                        npc_attitude_updates=[
                            UpdateNPCAttitudeConsequence(
                                npc_id="npc.fog_harbor.alan",
                                attitude="cautiously_cooperative",
                                note="调查员核对了时间与短信，阿岚开始提供可验证细节。",
                            )
                        ],
                        mark_scene_objectives_complete=[
                            MarkSceneObjectiveCompleteConsequence(
                                objective_id="objective.fog_harbor.question_alan",
                                scene_id="scene.fog_harbor_inn",
                            )
                        ],
                    )
                ],
                next_beats=["beat.fog_harbor_contradiction"],
            ),
            ScenarioBeat(
                beat_id="beat.fog_harbor_contradiction",
                title="连接账册与钟声矛盾",
                unlock_conditions=BeatCondition(any_of=[
                    BeatCondition(beat_status_is=BeatStatusIsCondition(beat_id="beat.fog_harbor_witness", status="completed")),
                    _verified_investigation_lead("clue.fog_harbor_footprints"),
                ]),
                complete_conditions=_verified_investigation_lead("clue.fog_harbor_missing_ledger_page"),
                consequences=[
                    BeatConsequence(
                        reveal_scenes=[
                            {"scene_id": "scene.fog_harbor_bell_tower"},
                            {"scene_id": "scene.fog_harbor_tower_mechanism"},
                        ],
                        mark_scene_objectives_complete=[
                            MarkSceneObjectiveCompleteConsequence(
                                objective_id="objective.fog_harbor.connect_evidence",
                                scene_id="scene.fog_harbor_bell_tower",
                            )
                        ],
                    )
                ],
                next_beats=["beat.fog_harbor_tower_mechanism"],
            ),
            ScenarioBeat(
                beat_id="beat.fog_harbor_tower_mechanism",
                title="解读钟楼退潮信号",
                unlock_conditions=BeatCondition.model_validate(
                    {
                        "beat_status_is": {
                            "beat_id": "beat.fog_harbor_contradiction",
                            "status": "completed",
                        }
                    }
                ),
                complete_conditions=_verified_investigation_lead("clue.fog_harbor_tide_mechanism"),
                consequences=[
                    BeatConsequence(
                        reveal_scenes=[{"scene_id": "scene.fog_harbor_tide_cave"}],
                        mark_scene_objectives_complete=[
                            MarkSceneObjectiveCompleteConsequence(
                                objective_id="objective.fog_harbor.decode_mechanism",
                                scene_id="scene.fog_harbor_tower_mechanism",
                            )
                        ],
                    )
                ],
                next_beats=["beat.fog_harbor_rescue"],
            ),
            ScenarioBeat(
                beat_id="beat.fog_harbor_rescue",
                title="在涨潮前找到林守潮",
                keeper_confirmation_required=True,
                unlock_conditions=BeatCondition.model_validate(
                    {
                        "beat_status_is": {
                            "beat_id": "beat.fog_harbor_tower_mechanism",
                            "status": "completed",
                        }
                    }
                ),
                complete_conditions=_verified_investigation_lead("clue.fog_harbor_cave_signal"),
                consequences=[
                    BeatConsequence(
                        mark_scene_objectives_complete=[
                            MarkSceneObjectiveCompleteConsequence(
                                objective_id="objective.fog_harbor.rescue_lin",
                                scene_id="scene.fog_harbor_tide_cave",
                            )
                        ],
                    )
                ],
                next_beats=["beat.fog_harbor_smuggling_evidence"],
            ),
            ScenarioBeat(
                beat_id="beat.fog_harbor_smuggling_evidence",
                title="固定秘密搬运证据链",
                unlock_conditions=BeatCondition.model_validate(
                    {
                        "beat_status_is": {
                            "beat_id": "beat.fog_harbor_rescue",
                            "status": "completed",
                        }
                    }
                ),
                complete_conditions=_verified_investigation_lead("clue.fog_harbor_smuggling_manifest"),
                consequences=[
                    BeatConsequence(
                        mark_scene_objectives_complete=[
                            MarkSceneObjectiveCompleteConsequence(
                                objective_id="objective.fog_harbor.secure_evidence",
                                scene_id="scene.fog_harbor_tide_cave",
                            )
                        ],
                    )
                ],
            ),
        ],
        npcs=[
            ScenarioNPC(
                npc_id="npc.fog_harbor.alan",
                name="阿岚",
                role="潮线旅店夜班柜员",
                initial_attitude="guarded",
                keeper_notes=[
                    "先报时间再说人；她藏起了缺页账册，也看见过一枚湿纽扣。"
                ],
            ),
            ScenarioNPC(
                npc_id="npc.fog_harbor.zhou",
                name="周伯",
                role="退役灯塔看守",
                initial_attitude="protective",
                keeper_notes=["否认保留钥匙，却能准确描述最近被海盐卡住的后门锁芯。"],
            ),
            ScenarioNPC(
                npc_id="npc.fog_harbor.shen",
                name="沈青",
                role="巡夜邮差",
                initial_attitude="helpful_but_nervous",
                keeper_notes=["钟声说法保持不变，但隐瞒自己替林守潮送过短信。"],
            ),
            ScenarioNPC(
                npc_id="npc.fog_harbor.lin",
                name="林守潮",
                role="失踪的潮汐记录员",
                initial_attitude="trapped_but_alert",
                keeper_notes=[
                    "他拒绝继续替搬运者校准钟声，因此被困潮洞；他只在获救后提供可核验名单。"
                ],
            ),
            ScenarioNPC(
                npc_id="npc.fog_harbor.he",
                name="贺凛",
                role="潮洞搬运头目",
                initial_attitude="hostile_and_cornered",
                keeper_notes=[
                    "只在潮洞终局由 Keeper 明确公开并登记在场；他会先威胁、再寻找退路，不会自动开战。"
                ],
                combat_profile=ScenarioNpcCombatProfile(
                    strength=65,
                    constitution=55,
                    size=65,
                    dexterity=55,
                    fighting_brawl=55,
                    dodge=27,
                    attack_label="格斗（斗殴）",
                    damage_expression="1d3+db",
                    firearm_profile=ScenarioNpcFirearmProfile(
                        weapon_id="npc-weapon.fog-harbor-he-revolver",
                        name="旧式 .32 左轮手枪",
                        skill_name="射击（手枪）",
                        skill_value=40,
                        damage_expression="1d8",
                        base_range_yards=15,
                        impaling=True,
                        attacks_per_round="1(3)",
                        magazine_capacity=6,
                        starting_loaded_ammo=6,
                        starting_reserve_ammo=12,
                        malfunction_threshold=100,
                        source_anchor="COC七版规则空白卡.xlsx 人物卡!B54:AJ56",
                    ),
                ),
            ),
        ],
        npc_investigation_plans=[
            NpcInvestigationPlan(
                plan_id="fog_harbor.search.shen_ledger",
                title="沈青核对第三夜交接",
                npc_id="npc.fog_harbor.shen",
                scene_id="scene.fog_harbor_inn",
                clue_id="clue.fog_harbor_missing_ledger_page",
                assignment=(
                    "核对林守潮的留言后，先在旅店公共厅用 Keeper 叙事确认沈青实际到场，并征得他同意。"
                    "他在柜台比对自留的交接便笺和旅店复写纸，"
                    "熟悉自己的交接记录，所以给一颗奖励骰；他不会交代夜里走过的路线。"
                    "若未达到难度，只可提示柜台压痕模糊、可以请阿岚取出原册，不把猜测当作完整账册证据。"
                    "不必等沈青：调查员可直接查复写纸，或用阿岚的时间证言交叉核对。"
                ),
                midway_message="柜台那盏灯老是晃。我正把复写纸一张张摊开，谁手边有支软铅笔？",
                skill="图书馆使用",
                skill_value=65,
                difficulty=CheckDifficulty.HARD,
                dice_modifier=1,
                duration_minutes=25,
            ),
            NpcInvestigationPlan(
                plan_id="fog_harbor.search.shen_steps",
                previous_plan_id="fog_harbor.search.shen_ledger",
                after_result="met",
                title="沈青沿夜邮路线辨认鞋印",
                npc_id="npc.fog_harbor.shen",
                scene_id="scene.fog_harbor_bell_tower",
                clue_id="clue.fog_harbor_footprints",
                assignment=(
                    "核实来客时刻后，沈青愿意按那班夜邮的路线再走一遍。等他到了钟楼广场，"
                    "让他对照码头石阶和后门门槛的湿痕。他只肯说鞋底的花纹，不肯说那晚自己见了谁。"
                    "若痕迹不清，调查员仍可问周伯或等水位下降。"
                ),
                skill="侦查", skill_value=55, difficulty=CheckDifficulty.REGULAR, duration_minutes=15,
            ),
            NpcInvestigationPlan(
                plan_id="fog_harbor.search.shen_counter",
                previous_plan_id="fog_harbor.search.shen_ledger",
                after_result="missed",
                title="沈青请阿岚核对柜台原册",
                npc_id="npc.fog_harbor.shen",
                partner_id="npc.fog_harbor.alan",
                scene_id="scene.fog_harbor_inn",
                clue_id="clue.fog_harbor_missing_ledger_page",
                assignment=(
                    "压痕难辨。若阿岚还在柜台，沈青用自己的交接便笺换她当面核对那一夜的装订线。"
                    "阿岚可以指出哪一页被撕走，不必交出其他住客姓名。"
                    "若她不愿配合，让沈青转述她提到的换班时间，调查员仍可亲查复写纸或另找她谈。"
                ),
                skill="说服", skill_value=45, difficulty=CheckDifficulty.REGULAR, duration_minutes=20,
            ),
            NpcInvestigationPlan(
                plan_id="fog_harbor.search.shen_mail",
                title="沈青向对岸查夜邮退件",
                npc_id="npc.fog_harbor.shen",
                scene_id="scene.fog_harbor_dock",
                clue_id="clue.fog_harbor_unsent_message",
                assignment=(
                    "沈青把手按在邮袋上：‘只查退件，不拆别人的信。’若他愿意帮忙，让他在交班前"
                    "从码头值班室拍一封查询电报。对岸一小时后回电，这段时间他可以去旅店。"
                    "查到退件编号，沈青才从袋底翻出林守潮没寄出去的短信。"
                    "若没查到，只转述退件往往送回潮线旅店，调查员可去柜台核对。"
                ),
                earliest_start=InvestigationStart(day=1, time="18:00"),
                latest_start=InvestigationStart(day=1, time="19:00"),
                skill="图书馆使用", skill_value=65, difficulty=CheckDifficulty.REGULAR,
                duration_minutes=10, reply_delay_minutes=60,
            ),
            NpcInvestigationPlan(
                plan_id="fog_harbor.search.zhou_dial",
                title="周伯重对旧钟楼的潮刻",
                npc_id="npc.fog_harbor.zhou",
                scene_id="scene.fog_harbor_tower_mechanism",
                required_briefing_clue_id="clue.fog_harbor_unsent_message",
                briefing_routes=[["clue.fog_harbor_footprints"], ["clue.fog_harbor_missing_ledger_page"]],
                guarded_reply="那夜进出的人，和退潮的钟声有什么关系？你得让我把这两件事对上。",
                ready_reply="把灯举高些。我不碰那根索，倒是可以替你们认一认旧刻度。",
                approach=NpcApproach(
                    wait_minutes=10, personal_stance="愿意私下交底",
                    line="你等一等。刚才人多，我没说。那钟盘上的刻痕有新有旧。你肯替我掌灯吗？",
                ),
                requires_witnessed_promise=True,
                clue_id="clue.fog_harbor_tide_mechanism",
                assignment=(
                    "周伯怕有人顺着钢索下礁。让他读过短信，再拿脚印或缺页的压痕说明有人赶在夜里进出。"
                    "若他愿意上楼，让他借灯光比对旧潮刻和新铜销。成功才说出第三声钟与最低潮相差多久。"
                    "若盐霜挡住刻线，调查员仍可亲查传动杆，或等下一阵风拉紧钢索。"
                ),
                skill="机械维修", skill_value=60, difficulty=CheckDifficulty.REGULAR, duration_minutes=10,
            ),
            NpcInvestigationPlan(
                plan_id="fog_harbor.search.alan_shift",
                title="阿岚比对换班签条",
                npc_id="npc.fog_harbor.alan",
                scene_id="scene.fog_harbor_inn",
                required_briefing_clue_id="clue.fog_harbor_unsent_message",
                guarded_reply="客人留下的东西，我不能光凭你一句话就翻出来。",
                ready_reply="是林先生的字。你等一下，我只对签条上的时辰，不报名字。",
                midway_message="换班的人还没走。我先把签条压在账本底下，你要问哪一班？",
                approach=NpcApproach(
                    wait_minutes=15,
                    line="趁伙计还没回来，咱们再说两句。那张纸上的时辰，你是想跟哪一班的签条对？",
                ),
                requires_witnessed_promise=True,
                clue_id="clue.fog_harbor_missing_ledger_page",
                assignment=(
                    "让阿岚看到林守潮请人核对记录的那一行。她怕被追究失职，只肯查时间，不说来客是谁。"
                    "若她亲口答应，可让她用换班签条对照装订线。查到时，她摊开缺页处的复写纸，"
                    "指向午夜后才有的第二道签收印。没查到时，她只指出原册藏在哪，调查员仍可亲查。"
                ),
                skill="会计", skill_value=55, difficulty=CheckDifficulty.REGULAR, duration_minutes=15,
            ),
        ],
        conclusions=[
            ScenarioConclusion(
                conclusion_id="conclusion.fog_harbor_resolved",
                required_clock_outcome="timely",
                title="钟声止于退潮",
                outcome=ScenarioConclusionOutcome.RESOLVED,
                public_epilogue=(
                    "调查员在涨潮前救出林守潮，并保全了受潮货签中的搬运记录。"
                    "当晚旧钟楼没有再响，码头与旅店留下的证据也首次能够相互核验。"
                ),
                public_follow_up_hook=(
                    "货签中仍有一枚外港仓库暗号，Keeper 可在幕间成长后决定是否延伸为后续案件。"
                ),
                keeper_notes=[
                    "完整证据足以收束本地搬运链，但不自动决定后续司法或超自然解释。",
                    "实际救援与证据条件满足后，可撤回安全地点再确认结局，无需重返潮洞。",
                ],
                required_completed_beat_ids=[
                    "beat.fog_harbor_smuggling_evidence"
                ],
                required_discovered_clue_ids=[
                    "clue.fog_harbor_cave_signal",
                    "clue.fog_harbor_smuggling_manifest",
                ],
            ),
            ScenarioConclusion(
                conclusion_id="conclusion.fog_harbor_partial",
                required_clock_outcome="timely",
                title="人已归来，钟声未解",
                outcome=ScenarioConclusionOutcome.PARTIAL,
                public_epilogue=(
                    "调查员在潮水封洞前带回林守潮，但受潮货签未能形成完整证据链。"
                    "雾港暂时安静下来，谁在利用钟声掩护搬运仍留待追查。"
                ),
                public_follow_up_hook="未解的货签暗号可作为下一次会话的公开调查线索。",
                keeper_notes=[
                    "这是救援成功、调查未完全收束的安全部分结局。",
                    "实际救援条件满足后，可撤回安全地点再确认结局，无需重返潮洞。",
                ],
                required_completed_beat_ids=["beat.fog_harbor_rescue"],
                required_discovered_clue_ids=["clue.fog_harbor_cave_signal"],
            ),
            ScenarioConclusion(
                conclusion_id="conclusion.fog_harbor_late_rescue",
                title="潮后归来",
                outcome=ScenarioConclusionOutcome.PARTIAL,
                public_epilogue=(
                    "原定救援窗口已经错过，调查员通过另行准备与补救带回了林守潮。"
                    "这不是无代价的及时救援，实际经过与后续影响以 Keeper 本次确认的记录为准。"
                ),
                public_follow_up_hook="本次补救的实际代价与仍未解决的问题，可由 Keeper 根据记录继续追踪。",
                required_completed_beat_ids=["beat.fog_harbor_rescue"],
                required_discovered_clue_ids=["clue.fog_harbor_cave_signal"],
                required_clock_outcome="late",
            ),
            ScenarioConclusion(
                conclusion_id="conclusion.fog_harbor_withdrawal",
                title="雾中撤离",
                outcome=ScenarioConclusionOutcome.ABANDONED,
                public_epilogue=(
                    "调查员带着已确认的公开线索离开雾港，没有让未经核验的猜测写入案件结论。"
                    "旧钟声仍在雾后回荡，本局以主动撤离收束。"
                ),
                public_follow_up_hook="Keeper 可保留尚未解决的公开线索，待未来会话重新进入雾港。",
                keeper_notes=["撤离必须由 Keeper 明确确认，不能由系统因超时自动触发。"],
                required_completed_beat_ids=["beat.fog_harbor_arrival"],
            ),
        ],
        pressure_clock=ScenarioPressureClock(
            clock_id="clock.fog_harbor_tide", title="涨潮救援窗口",
            resolution_beat_id="beat.fog_harbor_rescue", deadline_minutes=180,
            warning_remaining_minutes=30,
            urgent_guidance="潮路即将受阻；提示调查员权衡继续取证或优先救援。核心线索仍可通过替代路径取得。",
            overdue_guidance="原定潮路已不宜按原方案使用；请裁定等待退潮、追加准备或撤离。不得自动判定 NPC 死亡或删除线索。",
        ),
        language_preference=LanguagePreference.ZH_CN,
    )


def fog_harbor_bells_payload() -> dict[str, Any]:
    return build_fog_harbor_bells_scenario().model_dump(mode="json")
