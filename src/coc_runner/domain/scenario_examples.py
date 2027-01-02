from __future__ import annotations

from typing import Any

from coc_runner.domain.check_difficulty import CheckDifficulty
from coc_runner.domain.models import (
    BeatCondition, BeatConsequence, BeatStatusIsCondition, ClueFailForwardTrigger, ClueProgressState,
    ClueStateCondition, KeeperPromptPriority, LanguagePreference, MarkSceneObjectiveCompleteConsequence,
    QueueKPPromptConsequence, ScenarioBeat, ScenarioClue, ScenarioConclusion, ScenarioPressureClock,
    ScenarioConclusionOutcome, ScenarioNPC, ScenarioNpcCombatProfile, ScenarioScaffold, ScenarioScene,
    SceneObjective, UpdateNPCAttitudeConsequence, VisibilityScope,
)
from coc_runner.domain.npc_combat_profile import ScenarioNpcFirearmProfile
from coc_runner.domain.npc_investigation import InvestigationStart, NpcApproach, NpcInvestigationPlan


def build_whispering_guesthouse_scenario() -> ScenarioScaffold:
    return ScenarioScaffold(
        scenario_id="scenario.whispering_guesthouse",
        title="雾港旅店的低语",
        hook="老朋友来信：旅店老板封死了地下储物间，可每到夜里，门后都有人低声说话。",
        starting_location="雾港旅店",
        start_scene_id="scene.guesthouse_lobby",
        tags=["调查", "旅店", "低语", "多路径", "原创短模组"],
        scenes=[
            ScenarioScene(
                scene_id="scene.guesthouse_lobby",
                title="雾港旅店大堂",
                summary="老式煤气灯照着空荡荡的大堂。秦老板一遍遍擦着同一块柜台。",
                phase="investigation",
                revealed=True,
                linked_clue_ids=["clue.old_floorplan"],
                scene_objectives=[
                    SceneObjective(
                        objective_id="objective.lobby.observe_keeper",
                        text="看看老板是不是在躲储物间这个话题",
                        beat_id="beat.lobby_pressure",
                    )
                ],
                keeper_notes=[
                    (
                        "真相：维修工魏临在储物间里修煤架，架子塌了，把人困在里面。旧传声管把他的求救声送到了大堂。秦老板怕人追究失修，"
                        "先说门后没人，问急了才承认那晚叫过人来修。"
                    ),
                    "老板慌张不等于有罪，玩家问到哪儿，他就漏到哪儿。账房不用硬闯：可以请老板陪着查，也可以去后院找张嫂看管道。",
                    "开场先念信，说清低语什么时候响，再让玩家自己定怎么查。先别说破门后有个活人。",
                ],
            ),
            ScenarioScene(
                scene_id="scene.guesthouse_office",
                title="旅店账房",
                summary="账房里堆着旧账册、欠条和发黄的维修单。",
                phase="investigation",
                linked_clue_ids=["clue.old_floorplan", "clue.office_ledger"],
                scene_objectives=[
                    SceneObjective(
                        objective_id="objective.office.find_records",
                        text="找到指向地窖的记录",
                        beat_id="beat.office_records",
                    )
                ],
                keeper_notes=["账房平时锁着。说清来意，秦老板会陪着开门；不走这条路，张嫂手里的送货副联也写着同样的事。"],
            ),
            ScenarioScene(
                scene_id="scene.guesthouse_cellar",
                title="封死的地窖门",
                summary="走廊尽头的木门缠着铁链，门槛磨得发亮，缝里透出一股潮湿的腥味。",
                phase="investigation",
                linked_clue_ids=["clue.cellar_sigil", "clue.guesthouse_voice_trace"],
                scene_objectives=[
                    SceneObjective(
                        objective_id="objective.cellar.assess_whispers",
                        text="弄清门槛上的记号和门后的声音，想个安全靠近的办法",
                        beat_id="beat.cellar_entry",
                    )
                ],
                keeper_notes=[
                    "门后的煤架撑不了多久，硬砸门会塌。可以先隔着门说话，找人来撑住架子，或者从后院的管子联系里面的人。真要冒险，再叫检定。",
                    "门槛上的印记是维修工画的通风方向，不是什么仪式。玩家自己吓自己可以，别急着叫理智检定。",
                ],
            ),
            ScenarioScene(
                scene_id="scene.guesthouse_service_yard", title="旅店后院的传声管",
                summary="雨棚下堆着空煤筐，墙角露出一截旧传声管。管口积了雨水，凑近能听见断断续续的气流声。",
                phase="investigation",
                linked_clue_ids=["clue.office_ledger", "clue.cellar_sigil", "clue.guesthouse_voice_trace"],
                scene_objectives=[SceneObjective(
                    objective_id="objective.guesthouse.verify_response",
                    text="站在安全的地方听清是谁在说话，再决定要不要叫人帮忙",
                    beat_id="beat.guesthouse_crosscheck_voice",
                )],
                keeper_notes=[
                    "张嫂有送煤的副联，也看得懂旧管道的维修说明。不想进账房、不想靠近地窖门的队伍可以走这边。",
                    "敲管子、喊话只是联系上了，人还没出来，也不知道伤得重不重。玩家要走，就让他们带着听到的内容去叫人，或者就此收场。",
                ],
            ),
        ],
        clues=[
            ScenarioClue(
                clue_id="clue.old_floorplan",
                title="旅店旧图纸",
                text="图纸上，账房后面原本有一条窄道，通往地下储物间。",
                visibility_scope="kp_only",
                core_clue_flag=True,
                alternate_paths=["跟老板说好，看柜台里的旧图纸", "请张嫂指认后院的旧管道通到哪儿"],
                fail_forward_text="图纸糊了看不清，张嫂也能指出账房后的窄道和后院的管口，只是要等她忙完手上的活。",
                language_preference=LanguagePreference.ZH_CN,
            ),
            ScenarioClue(
                clue_id="clue.office_ledger",
                title="储物间账本残页",
                text="残页上记着有人夜里多搬了几趟煤，地窖钥匙却没人登记借出。",
                visibility_scope="kp_only",
                core_clue_flag=True,
                alternate_paths=["请老板陪着查账本", "到后院看张嫂留着的送煤副联"],
                fail_forward_text="纸湿了，搬煤的时间还认得出。副联或送货人也能对上，只是要多等一会儿，老板也会看出他们在查什么。",
                language_preference=LanguagePreference.ZH_CN,
            ),
            ScenarioClue(
                clue_id="clue.cellar_sigil",
                title="地窖门槛符号",
                text="门槛内侧有个歪斜的旧印记，被人描过好几遍。",
                visibility_scope="kp_only",
                core_clue_flag=True,
                alternate_paths=["隔开一段距离，看门槛的磨痕和记号", "请张嫂拿出同样的管道维修记号来比"],
                fail_forward_text="没看出记号，也会注意到门槛磨得太厉害，气味也不对：这扇门最近有人动过。",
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
                text=(
                    "后院的管口和地窖门后，声音停顿的地方一模一样。问一句，那边就敲三短一长，接着传来半句话：先把煤架撑住。这不是回声，"
                    "有人在答话。"
                ),
                visibility_scope="kp_only", core_clue_flag=True,
                alternate_paths=["隔着地窖门问话，听敲击怎么回", "从后院的传声管喊话，再请张嫂说说管子怎么走"],
                fail_forward_text="听不清名字，也听得出是在回话，而且架子不稳。换个位置、等雨小一点，或者叫熟悉管道的人来，都能再试。",
                language_preference=LanguagePreference.ZH_CN,
            ),
        ],
        beats=[
            ScenarioBeat(
                beat_id="beat.lobby_pressure",
                title="稳住老板，找到账房",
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
                                prompt_text="秦老板看到旧图纸，手上的抹布停了一下。",
                                category="npc_reaction",
                                scene_id="scene.guesthouse_lobby",
                                reason="玩家找到了旧图纸",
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
                title="查清账房的记录",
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
                                attitude="防备",
                                note="老板开始绕开跟地窖有关的话。",
                            )
                        ],
                        queue_kp_prompts=[
                            QueueKPPromptConsequence(
                                prompt_text="谁提起地窖，秦老板先说没这回事，再含糊改口。",
                                category="npc_reaction",
                                scene_id="scene.guesthouse_office",
                                reason="账房的记录对不上老板的说法",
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
                                prompt_text="门后的低语要不要叫理智检定，看玩家被吓到什么程度。",
                                category="sanity_review",
                                scene_id="scene.guesthouse_cellar",
                                reason="玩家走到了地窖门前",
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
                title="低语吓到谁了",
                scene_objective="想想这声音是求救、是危险，还是别的什么",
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
                beat_id="beat.guesthouse_crosscheck_voice", title="把账页、记号和回应连起来",
                scene_objective="弄清门后是谁，再决定自己动手、叫人帮忙还是离开",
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
                initial_attitude="戒备",
                tells=[
                    "煤是夜里送的，走后院，这几天雨大，送得比平时晚。",
                    "账房平时锁着，要查账我陪着进去。",
                    "这房子比我年纪还大，水管夜里爱响。",
                ],
                keeper_notes=[
                    "他知道那晚叫了魏临来修，但没看见架子塌。怕担责任，先说没人，再承认叫过人。里面的人怎么样，他说不准。",
                    "说清是要救人，他会交出账页和钥匙。就算被说动，他还是怕，也不会因此认罪。",
                ],
            ),
            ScenarioNPC(
                npc_id="npc.guesthouse_housekeeper", name="张嫂", role="旅店值夜人",
                initial_attitude="谨慎",
                tells=[
                    "送煤的单子我都留着副联，要对时间找我。",
                    "后院那截传声管早就不用了，以前前台靠它喊厨房。",
                    "这几晚都是我值夜，雨一停就能听见管子里有风。",
                ],
                keeper_notes=[
                    "熟悉后院的传声管，留着送煤的副联，愿意帮忙核对。她只说自己看见的搬煤时间，不知道老板在瞒什么。",
                    "她不肯把住客的登记给外人看。被吓着了就不再开口，玩家可以改去找送货人，或者等修理的人来。",
                ],
            ),
            ScenarioNPC(
                npc_id="npc.guesthouse_repairer", name="魏临", role="夜间维修工",
                initial_attitude="心神不宁",
                tells=[
                    "架子塌了，我出不来，先找东西把它撑住。",
                    "别一下子搬，先从上面那几袋煤卸起。",
                ],
                keeper_notes=[
                    "困在煤架后面，能顺着旧传声管断断续续地说话。先别报他的名字，等玩家问出来或把人救出来。",
                    "他要人先撑住架子，自己出不来。救没救成、伤得怎样，看玩家怎么做。",
                ],
            ),
        ],
        conclusions=[
            ScenarioConclusion(
                conclusion_id="conclusion.guesthouse_resolved", title="让低语有了回应",
                outcome=ScenarioConclusionOutcome.RESOLVED,
                public_epilogue=(
                    "搬煤的时间、管子上的记号、门后那个会答话的声音，终于连成了一件事。封住的地窖不再是旅店里没人肯提的话题。"
                    "旅店失修的账，也该有人来算了。"
                ),
                public_follow_up_hook="维修单的背面，还写着另一处旧管道的地址。",
                keeper_notes=["人救没救出来、伤得怎样，按刚才发生的改一改尾声再念。"],
                required_completed_beat_ids=["beat.guesthouse_crosscheck_voice"],
                required_discovered_clue_ids=["clue.office_ledger", "clue.cellar_sigil", "clue.guesthouse_voice_trace"],
                required_current_scene_ids=["scene.guesthouse_cellar", "scene.guesthouse_service_yard", "scene.guesthouse_lobby"],
            ),
            ScenarioConclusion(
                conclusion_id="conclusion.guesthouse_partial", title="在雨棚下等人来",
                outcome=ScenarioConclusionOutcome.PARTIAL,
                public_epilogue="调查员记下听到的声音和通往地窖的路，退到雨棚下等人来帮忙。门后是谁、怎么样了，今晚还没有答案。",
                public_follow_up_hook="可以带懂旧管道的人回来再听一次，或者去查那晚是谁送的货。",
                keeper_notes=["队伍选择等外援时用这个结局。没弄清的事留给下一场。"],
                required_completed_beat_ids=["beat.lobby_pressure"],
                required_discovered_clue_ids=["clue.old_floorplan"],
            ),
            ScenarioConclusion(
                conclusion_id="conclusion.guesthouse_withdrawal", title="离开低语中的旅店",
                outcome=ScenarioConclusionOutcome.ABANDONED,
                public_epilogue="调查员离开了旅店。大堂的灯还亮着，低语也没有停。",
                public_follow_up_hook="老朋友还在等回信。",
                keeper_notes=["玩家说要走时用这个结局。没人说话、检定失败都不算要走。"],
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
        hook="守夜人说，每到深夜，档案馆的地下楼梯间就飘出一股焦味，还有金属刮擦的声音。",
        starting_location="旧城区档案馆",
        start_scene_id="scene.archive_reading_room",
        tags=["调查", "档案馆", "雨夜", "小型剧本"],
        scenes=[
            ScenarioScene(
                scene_id="scene.archive_reading_room",
                title="阅览室",
                summary="昏黄的台灯下摆着没归档的借阅目录，守夜人陆先生提着手电站在桌边。雨声盖住了街上的动静。",
                phase="investigation",
                revealed=True,
                linked_clue_ids=["clue.burned_memo"],
                scene_objectives=[
                    SceneObjective(
                        objective_id="objective.archive.review_catalog",
                        text="看看闭馆以后有没有人进过地下",
                        beat_id="beat.archive_review_catalog",
                    )
                ],
                keeper_notes=[
                    (
                        "真相：一份市政工程复检的原件碍了人的事，代理借阅人想用假卷宗换掉它。他带进来一支修复用的加热铜筒，烫坏了楼梯，"
                        "也烧出了烟。声音和热气都从这东西来，没有鬼。"
                    ),
                    "陆先生怕丢工作，因为是他放人进来的。先谈事实和安全，再谈责任，他就肯带路、拿出目录副本。他没看见有人毁档，别让他说看见了。",
                    "别逼玩家下楼，也别急着打起来。他们可以去后院找修复师，也可以封住现场等人。真有危险再叫检定。",
                ],
            ),
            ScenarioScene(
                scene_id="scene.archive_basement_stairs",
                title="地下楼梯间",
                summary="楼梯扶手烫手，台阶边缘有细碎的擦痕，像是拖过什么重东西。",
                phase="investigation",
                revealed=False,
                linked_clue_ids=["clue.burn_mark", "clue.burned_memo"],
                scene_objectives=[
                    SceneObjective(
                        objective_id="objective.archive.inspect_stairs",
                        text="决定要不要马上下去",
                        beat_id="beat.archive_inspect_stairs",
                    )
                ],
                keeper_notes=["有人在这儿待久了，就写写压抑和灼热的感觉。"],
            ),
            ScenarioScene(
                scene_id="scene.archive_storage",
                title="地下保管间",
                summary="保管柜前散着两份编号一样的卷宗封面，矮窗外有一条检修道通向后院。",
                linked_clue_ids=["clue.archive_duplicate_register", "clue.archive_repair_tag"],
                scene_objectives=[SceneObjective(
                    objective_id="objective.archive.compare_originals",
                    text="比一比两份卷宗，看看哪些东西要保住",
                    beat_id="beat.archive_secure_evidence",
                )],
                keeper_notes=[
                    "原件写着旧堤工程还有一项复检没做，换上去的那份少了签收附页。",
                    "从楼梯能到，修复师也能从后院指出检修道。会机械维修的人进得更快、更稳；不会也进得来，只是慢。",
                    "先问玩家怎么绕开热铜筒、怎么对付烟，再叫检定。",
                ],
            ),
            ScenarioScene(
                scene_id="scene.archive_repair_shed",
                title="后院检修棚",
                summary="棚下晾着被雨打湿的工具袋，修复师陶简正在找一支登记过的铜筒。",
                linked_clue_ids=["clue.burn_mark", "clue.archive_repair_tag", "clue.archive_duplicate_register"],
                scene_objectives=[SceneObjective(
                    objective_id="objective.archive.trace_equipment",
                    text="拿领用记录和卷宗副本对一对，看那晚谁来过",
                    beat_id="beat.archive_secure_evidence",
                )],
                keeper_notes=[
                    "陶简只想保住工作和工具，不是敌人。他会说铜筒怎么用，也认得编号。",
                    "他手里有签收附页的压印副本。不想下楼的队伍在这儿就能发现卷宗被换过。",
                    "要是打起来，先把场面收住。卷宗的事，还能从阅览室目录和保管间的原件查到。",
                ],
            ),
        ],
        clues=[
            ScenarioClue(
                clue_id="clue.burned_memo",
                title="烧焦便笺",
                text="便笺上写着：地下的保管柜临时加了锁，夜里有人借走一份不该外借的卷宗。",
                visibility_scope="kp_only",
                core_clue_flag=True,
                alternate_paths=["拿阅览室的借阅目录和陆先生放行的时间对一对", "看楼梯口夹着的便笺副联"],
                fail_forward_text="没搜到，陆先生也记得副联放在哪儿。他会慢吞吞地去找，一边担心被追究。",
                language_preference=LanguagePreference.ZH_CN,
            ),
            ScenarioClue(
                clue_id="clue.burn_mark",
                title="楼梯灼痕",
                text="扶手和台阶相接的地方有新的灼痕，像有人拖着滚烫的金属走过。",
                visibility_scope="kp_only",
                core_clue_flag=True,
                alternate_paths=["摸摸楼梯扶手的余温，找焦味从哪儿来", "请陶简拿工具袋上的焦痕和铜筒编号来比"],
                fail_forward_text="没看出来，热气和焦味也指着楼下。还可以去后院问铜筒，只是要多等一会儿，烟也可能熏坏纸。",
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
                text="两份卷宗编号相同，签收附页却差一处：副本上写着旧堤工程还有复检没做完，换进去的那份没有这一栏。",
                visibility_scope=VisibilityScope.KP_ONLY,
                core_clue_flag=True,
                alternate_paths=["比较保管间里的原件和替换件", "向后院的修复师借签收页的压印副本"],
                fail_forward_text="看不出门道，也会发现两张附页的格式不一样。陆先生或陶简能拿出副本，只是要多花时间，原件上的字也可能花了。",
                language_preference=LanguagePreference.ZH_CN,
            ),
            ScenarioClue(
                clue_id="clue.archive_repair_tag",
                title="铜筒领用与维修单",
                text=(
                    "铜筒上的编号和维修单一致，领用时间早于闭馆，委托人就是当晚那位代理借阅人。楼梯为什么发烫有了解释；"
                    "他拿这东西来做什么，单子上没写。"
                ),
                visibility_scope=VisibilityScope.KP_ONLY,
                core_clue_flag=True,
                alternate_paths=["读地下铜筒上的铭牌，和附着的维修单对一对", "请陶简拿出领用底单，说说铜筒怎么用"],
                fail_forward_text="拆不开就别硬拆。等铜筒凉下来，或者去后院看底单，编号都对得上，只是多花些时间。",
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
                                prompt_text="守夜人提到地下楼梯间时压低了声音，朝走廊尽头看了一眼。",
                                category="npc_reaction",
                                scene_id="scene.archive_reading_room",
                                reason="玩家查到了阅览室的借阅目录",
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
                                prompt_text="有人要继续往下走。这里要不要叫理智检定，要不要先提醒一声危险？",
                                category="hazard_review",
                                scene_id="scene.archive_basement_stairs",
                                reason="楼梯间又烫又黑",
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
                title="要不要继续往下",
                scene_objective="马上下楼、叫人来，还是先稳一稳",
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
                title="查清卷宗和铜筒从哪儿来",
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
                initial_attitude="紧张",
                tells=[
                    "这几夜楼下都有焦味，我一个人不敢下去看。",
                    "借阅单的副联我收着，要看得等我找一找。",
                    "我隔两个钟头走一圈，走到楼梯口就回来。",
                ],
                keeper_notes=[
                    "他看见代理借阅人闭馆后进来，没看见有人毁档。让他只说自己看见的。",
                    "他会先躲开放人进来的事。让他觉得安全，他就肯拿出副联和目录；要他一个人下楼，不行。",
                ],
            ),
            ScenarioNPC(
                npc_id="npc.archive_restorer", name="陶简", role="临时文书修复师",
                initial_attitude="提防",
                tells=[
                    "请我来的人姓佟，说是替人代借卷宗的，工钱先付了一半。叫我烘纸，受潮的一张张烘平。",
                    "那支铜筒登记过，用完得还，我正找它。",
                    "纸受了潮不能急，火大一点字就花了。",
                ],
                keeper_notes=[
                    "代理借阅人请他来修东西，他以为只是烘干受潮的纸。后来发现签收栏不一样，就悄悄留了一张压印副本。",
                    "他愿意拿出副本、说明设备，但不会替玩家去冒险，也不会把工具全交出来。谈崩了，保管间里还有原件可查。",
                ],
            ),
        ],
        conclusions=[
            ScenarioConclusion(
                conclusion_id="conclusion.archive_resolved", title="雨停前的原件",
                outcome=ScenarioConclusionOutcome.RESOLVED,
                public_epilogue="雨快停的时候，借阅目录、签收附页和铜筒的维修单摆在了同一张桌上。那晚发生了什么，已经不用再猜。谁该负责，是天亮以后的事。",
                public_follow_up_hook="签收附页上那个旧堤复检的编号，指向河岸工程的档案。",
                keeper_notes=["铜筒还烫不烫、有没有人受伤，按刚才发生的改一改尾声再念。"],
                required_completed_beat_ids=["beat.archive_secure_evidence"],
                required_discovered_clue_ids=["clue.archive_duplicate_register", "clue.archive_repair_tag"],
                required_current_scene_ids=["scene.archive_storage", "scene.archive_repair_shed"],
            ),
            ScenarioConclusion(
                conclusion_id="conclusion.archive_partial", title="封馆待查",
                outcome=ScenarioConclusionOutcome.PARTIAL,
                public_epilogue="调查员记下夜里的借阅和楼梯的异样，封住现场，等天亮再来人。卷宗为什么不一样、热气从哪儿来，还没有全部弄清。",
                public_follow_up_hook="馆方等着重新核对借阅单和签收附页。",
                keeper_notes=["还没查到的真相别在这里说破，留给下一场。"],
                required_completed_beat_ids=["beat.archive_inspect_stairs"],
                required_discovered_clue_ids=["clue.burn_mark"],
            ),
            ScenarioConclusion(
                conclusion_id="conclusion.archive_withdrawal", title="带着疑问离馆",
                outcome=ScenarioConclusionOutcome.ABANDONED,
                public_epilogue="调查员离开了档案馆。楼梯间的焦味还没散，没有人说得清那晚到底是怎么回事。",
                public_follow_up_hook="守夜人的值班室里，灯还亮着。",
                keeper_notes=["玩家说要走时用这个结局。"],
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
        hook="深夜停电，私人诊所的备用灯忽明忽暗。护士坚持说，她听见病历室里有金属碰撞的声音。",
        starting_location="河岸私立诊所",
        start_scene_id="scene.clinic_reception",
        tags=["调查", "诊所", "停电", "小型剧本"],
        scenes=[
            ScenarioScene(
                scene_id="scene.clinic_reception",
                title="诊所前台",
                summary="前台的台灯靠备用电池勉强亮着，许护士守着登记台。潮湿的空气里混着消毒水和焦味。",
                phase="investigation",
                revealed=True,
                linked_clue_ids=["clue.intake_log"],
                scene_objectives=[
                    SceneObjective(
                        objective_id="objective.clinic.review_intake",
                        text="查出停电前最后进病历室的人",
                        beat_id="beat.clinic_review_intake",
                    )
                ],
                keeper_notes=[
                    (
                        "真相：诊所多收了钱，记录都装在一只封箱里。管理人趁停电叫人把箱子改送私人仓库；临时护工只管搬柜子，没看见有人销毁。"
                        "旧线路接上移动柜的充电器就过载了，冷光是应急灯，不是鬼。"
                    ),
                    "许护士怕病人的名字和病历传出去。她愿意说时间、封箱编号和交接的经过；谁得了什么病，怎么问都不讲。",
                    "两条路都走得通：顺着病历柜的封条查，或者从机房的维修单和护工手里的副联查。",
                ],
            ),
            ScenarioScene(
                scene_id="scene.clinic_records",
                title="病历室",
                summary="金属档案柜半开着，冷白的应急灯照出地上一道拖拽的浅痕。",
                phase="investigation",
                revealed=False,
                linked_clue_ids=["clue.cabinet_key", "clue.clinic_transfer_ledger"],
                scene_objectives=[
                    SceneObjective(
                        objective_id="objective.clinic.inspect_records",
                        text="先查病历柜，还是先安抚慌张的护士",
                        beat_id="beat.clinic_inspect_records",
                    )
                ],
                keeper_notes=[
                    "许护士可以陪着看封条和柜子编号，不用翻病人的资料。钥匙要玩家找到或开口借，才给。",
                    "硬撬会弄坏封条，也会把人引来。没有钥匙，移柜副联上也有编号。",
                ],
            ),
            ScenarioScene(
                scene_id="scene.clinic_service_yard", title="机房外侧",
                summary="应急灯把墙上的旧线路图照得发白。电工唐芸正把一台没插电的充电器从雨水里挪出来。",
                linked_clue_ids=["clue.clinic_power_work_order", "clue.clinic_transfer_ledger"],
                scene_objectives=[SceneObjective(
                    objective_id="objective.clinic.trace_power",
                    text="先别急着送电，查查维修单和移动柜的领用记录",
                    beat_id="beat.clinic_inspect_records",
                )],
                keeper_notes=[
                    "唐芸能讲清线路为什么过载、维修单是什么时候开的。是谁干的，她不知道。只抄编号的话，不用碰带电的东西。",
                    "修不好线路，也能从维修单、领用抄页和护工的话里查，只是要等电工腾出手。",
                ],
            ),
            ScenarioScene(
                scene_id="scene.clinic_observation", title="观察室外廊",
                summary="外廊的长椅旁停着一辆装着封箱的推车，临时护工老余在等护士来交接。",
                linked_clue_ids=["clue.clinic_handover_receipt", "clue.clinic_transfer_ledger"],
                scene_objectives=[SceneObjective(
                    objective_id="objective.clinic.crosscheck_custody",
                    text="查清封箱编号、送去哪儿、停电前后发生了什么，再想怎么保住记录",
                    beat_id="beat.clinic_crosscheck_transfer",
                )],
                keeper_notes=[
                    "病人一直有护士照看，不用玩家操心。让护士陪着，就能看交接副联。",
                    "老余留着第一版交接地点，后来有人口头叫他改送私人仓库。箱里是什么、有没有人销毁记录，他都不知道。",
                ],
            ),
        ],
        clues=[
            ScenarioClue(
                clue_id="clue.intake_log",
                title="夜班登记簿",
                text="登记簿上，停电前最后进病历室的是一名临时护工。",
                visibility_scope="kp_only",
                core_clue_flag=True,
                alternate_paths=["请许护士对一对夜班进出记录", "请临时护工说说移柜的事，看他自己的签到副联"],
                fail_forward_text="查不出来、说不动人，也能问到大概的时间和护工是谁，只是慢一些，护士要在旁边陪着。最后一个进门的，不一定就是做坏事的。",
                language_preference=LanguagePreference.ZH_CN,
            ),
            ScenarioClue(
                clue_id="clue.cabinet_key",
                title="病历柜钥匙",
                text="病历柜背后挂着备用钥匙。说清用途，许护士也肯借值班的那把，不过病人的资料谁也不能往外说。",
                visibility_scope="kp_only",
                language_preference=LanguagePreference.ZH_CN,
            ),
            ScenarioClue(
                clue_id="clue.clinic_transfer_ledger", title="移柜登记抄页",
                text="抄页上只有移动柜的编号和时间：同一只封箱，停电前写着送院内资料室，停电后的交接栏却改成了院外仓库。上面没有病人的名字。",
                visibility_scope=VisibilityScope.KP_ONLY, core_clue_flag=True,
                alternate_paths=["在病历室对封条编号和移柜登记", "在机房借领用抄页，或看外廊护工的副联"],
                fail_forward_text="没找到，也会看出交接栏有涂改。再请护士或护工拿副联来，多等一会儿，时间也只能对个大概。",
                language_preference=LanguagePreference.ZH_CN,
            ),
            ScenarioClue(
                clue_id="clue.clinic_power_work_order", title="备用线路维修单",
                text="备用线路本来只供应急灯，停电前有人把移动柜的充电器接了上去。线路过载、灯光发冷都说得通；是不是有人故意的，单子上看不出来。",
                visibility_scope=VisibilityScope.KP_ONLY, core_clue_flag=True,
                alternate_paths=["请机房的电工拿维修单和充电器的编号来比", "请护士拿前台的维修单副本，和移柜时间对一对"],
                fail_forward_text="修不了，也读得出维修单上的时间和设备编号，等电工来解释就行。代价是多花时间，或者纸受了潮。",
                language_preference=LanguagePreference.ZH_CN,
            ),
            ScenarioClue(
                clue_id="clue.clinic_handover_receipt", title="封箱交接副联",
                text="封箱编号和移柜登记一致。第一版写着送院内资料室，后面又别了一张手写便条，改送私人仓库，接收栏没有人签字。",
                visibility_scope=VisibilityScope.KP_ONLY, core_clue_flag=True,
                alternate_paths=["请外廊的护工拿出自己留着的交接副联", "请护士从前台的登记复本里找接收人和那张便条"],
                fail_forward_text="谈不拢，副本也还在：让护士陪着看，或者回前台拿复本。护工会更小心，玩家要多等一会儿。",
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
                                prompt_text="护士说到病历室就突然打住，叫调查员先别开门。",
                                category="npc_pressure",
                                scene_id="scene.clinic_reception",
                                priority=KeeperPromptPriority.HIGH,
                                reason="护士怕病人的事传出去，也怕那次说不清的交接",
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
                scene_objective="对一对移柜记录和维修单：走病历室或机房都行，不一定要钥匙",
                complete_conditions=BeatCondition.model_validate({"any_of": [
                    {"clue_discovered": {"clue_id": "clue.cabinet_key"}},
                    {"clue_discovered": {"clue_id": "clue.clinic_power_work_order"}},
                ]}),
                consequences=[BeatConsequence(
                    reveal_scenes=[{"scene_id": "scene.clinic_observation"}],
                    queue_kp_prompts=[QueueKPPromptConsequence(
                        prompt_text="有人要靠近设备或者拦下交接：问清楚他怎么做，再决定要不要叫检定。",
                        category="hazard", scene_id="scene.clinic_service_yard",
                        priority=KeeperPromptPriority.HIGH,
                        reason="玩家走进了病历室",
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
                beat_id="beat.clinic_crosscheck_transfer", title="把移柜、线路和交接连起来",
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
                initial_attitude="焦急",
                tells=[
                    "停电的时候我在前台，手电照着登记簿。",
                    "病历室我没敢一个人进去，里头有铁碰铁的声音。",
                    "病人的资料我不能给人看，别的你们尽管问。",
                ],
                keeper_notes=[
                    "她知道柜子被搬走了，不知道管理人在遮掩多收的钱。护住病人的资料是她的底线，再讨她喜欢也不会松口。",
                    "她慌，不等于她有罪，也不等于她糊涂。说清用途、不碰坏封条，她就配合；吓唬她，她会去叫主管或者别的证人。",
                ],
            ),
            ScenarioNPC(
                npc_id="npc.clinic_orderly", name="老余", role="临时护工", initial_attitude="戒备",
                tells=[
                    "我是来顶班的，推车搬柜子都归我。",
                    "柜子带轮子，一个人推得动，就是过门槛费劲。",
                    "交接单要两边签字，少一边我就不走。",
                ],
                keeper_notes=[
                    "他只管搬柜子。收到两个交接地点，就把第一张副联留下了。有没有人销毁记录，他没看见。",
                    "他怕被当成小偷，护士在场就愿意对编号。逼急了他不开口，玩家还能去查前台的复本。",
                ],
            ),
            ScenarioNPC(
                npc_id="npc.clinic_technician", name="唐芸", role="夜间维修电工", initial_attitude="谨慎",
                tells=[
                    "地上有水，没查清以前别送电。",
                    "墙上那张线路图是老的，看着像，也得对着单子查。",
                    "机房夜里就我一个人，有动静我听得见。",
                ],
                keeper_notes=[
                    "她不想别人乱动设备，愿意拿维修单、讲线路。谁干的她不猜，也不会为谁冒险去送电。",
                    "没人会修也没关系，她可以陪着看纸上的编号，不用检定。",
                ],
            ),
        ],
        conclusions=[
            ScenarioConclusion(
                conclusion_id="conclusion.clinic_resolved", title="照回登记簿",
                outcome=ScenarioConclusionOutcome.RESOLVED,
                public_epilogue=(
                    "移柜编号、线路维修单和交接副联摆在一起，封箱要去哪里终于说得清了。那次没人签字的交接停了下来，备用灯也不再那么瘆人。"
                    "剩下的，是该谁负责的问题。"
                ),
                public_follow_up_hook="那张便条上只有代收的地点和日期，没写是谁来运。",
                keeper_notes=["来没来电、有没有人受伤，按刚才发生的改一改尾声再念。"],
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
                public_epilogue="调查员记下夜班的进出和移柜的事，守在前台，等工作人员来处理。封箱要送去哪里，线路为什么会坏，今晚还没弄清。",
                public_follow_up_hook="封箱的编号和接收人还没查到底。",
                keeper_notes=["没弄清的事别在这里说破，留给下一场。"],
                required_completed_beat_ids=["beat.clinic_review_intake"],
                required_discovered_clue_ids=["clue.intake_log"],
            ),
            ScenarioConclusion(
                conclusion_id="conclusion.clinic_withdrawal", title="在停电夜撤离",
                outcome=ScenarioConclusionOutcome.ABANDONED,
                public_epilogue="调查员离开了诊所。身后的备用灯又闪了几下，病历室的门还关着。",
                public_follow_up_hook="许护士说，有消息会再联系他们。",
                keeper_notes=["玩家说要走时用这个结局。"],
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
            "雾港镇停了二十年的旧钟，连着三夜在退潮时响起。第三夜过后，潮汐记录员林守潮不见了。下一次退潮之前，得弄清钟声和他的去向。"
        ),
        starting_location="雾港码头",
        start_scene_id="scene.fog_harbor_dock",
        tags=["调查", "海雾", "钟声", "失踪", "适合第一次开团"],
        scenes=[
            ScenarioScene(
                scene_id="scene.fog_harbor_dock",
                title="雾港码头",
                summary=(
                    "傍晚六点，末班渡船刚刚离岸。潮水正退，湿石阶上只剩半串通向镇里的脚印。远处那座停了二十年的旧钟楼，传来一声沉闷的余响。"
                ),
                revealed=True,
                linked_clue_ids=[
                    "clue.fog_harbor_footprints",
                    "clue.fog_harbor_unsent_message",
                ],
                scene_objectives=[
                    SceneObjective(
                        objective_id="objective.fog_harbor.choose_first_lead",
                        text="跟着湿脚印走，或者去找最后见过林守潮的人",
                        beat_id="beat.fog_harbor_arrival",
                    )
                ],
                keeper_notes=[
                    "检定失败也看得出脚印往镇里去。成功了再给鞋纹、走得多快，或者哪里站得稳。",
                    (
                        "有人打听林守潮的信，就让巡夜邮差沈青在码头收班。第一晚六点到七点，可以请他向对岸查件；等回音的时候，先去旅店也行。"
                        "错过了，柜台那边也能找到信。"
                    )
                ],
            ),
            ScenarioScene(
                scene_id="scene.fog_harbor_inn",
                title="潮线旅店公共厅",
                revealed=True,
                summary=(
                    "公共厅里还留着第三夜的样子，有两张椅子没人挪过。夜班柜员守着柜台，愿意先跟调查员对一对时间。"
                ),
                linked_clue_ids=[
                    "clue.fog_harbor_unsent_message",
                    "clue.fog_harbor_missing_ledger_page",
                ],
                scene_objectives=[
                    SceneObjective(
                        objective_id="objective.fog_harbor.question_alan",
                        text="拿阿岚说的第三夜，和旅店的记录对一对",
                        beat_id="beat.fog_harbor_witness",
                    )
                ],
                keeper_notes=[
                    "阿岚总是先报时间，再说人。缺页的账册是她锁起来的，没人问到她不会主动讲。",
                    "玩家看过林守潮的留言后，可以让巡夜邮差沈青来公共厅。他愿意帮忙的话，就派他去查。不等他也行：直接看复写纸，或者追问阿岚。",
                ],
            ),
            ScenarioScene(
                scene_id="scene.fog_harbor_bell_tower",
                title="旧钟楼外侧广场",
                revealed=True,
                summary=(
                    "停了多年的钟楼俯瞰着退潮的海湾。外面的广场随便走，后门朝着礁岸；楼里怎么进，还得再找。"
                ),
                linked_clue_ids=[
                    "clue.fog_harbor_footprints",
                    "clue.fog_harbor_missing_ledger_page",
                ],
                scene_objectives=[
                    SceneObjective(
                        objective_id="objective.fog_harbor.connect_evidence",
                        text="把码头、旅店和钟楼的线索连起来",
                        beat_id="beat.fog_harbor_contradiction",
                    )
                ],
                keeper_notes=[
                    "凑近看，门槛干得反常，锁芯周围结着新鲜的盐晶。这里只给看得见、听得到的东西，先别说林守潮在哪儿、是谁在搬货。",
                    "旅店和钟楼外面开场就能去，分头走也行，不用先追脚印。钟楼里面和潮洞，要等线索指到那里。",
                    "短信和账册能对上时间，后门的鞋印和账册的压痕也能对上。有两样对得上，就让他们进机械层。",
                ],
            ),
            ScenarioScene(
                scene_id="scene.fog_harbor_tower_mechanism",
                title="旧钟楼机械层",
                summary=(
                    "窄楼梯通到停摆的大钟旁边，传动杆上结着一层盐霜。墙上有一面认不太清的刻度盘。这套东西连着什么、做什么用，要凑近了看。"
                ),
                revealed=False,
                linked_clue_ids=[
                    "clue.fog_harbor_tide_mechanism",
                    "clue.fog_harbor_cave_signal",
                ],
                scene_objectives=[
                    SceneObjective(
                        objective_id="objective.fog_harbor.decode_mechanism",
                        text="弄清钟声、钢索和最低潮的关系",
                        beat_id="beat.fog_harbor_tower_mechanism",
                    )
                ],
                keeper_notes=[
                    "这套机械没有什么邪门的：有人借着雾，用它给潮洞里的人发撤离的信号。",
                    "凑近了能看到新铜销、通往礁岸的钢索，刻度正好停在最低潮前二十分钟。玩家动手查了再给，别在进门时就念出来。",
                ],
            ),
            ScenarioScene(
                scene_id="scene.fog_harbor_tide_cave",
                title="退潮潮洞",
                summary=(
                    "退潮后，礁岸下露出一个湿滑的洞口。海浪的回声盖住了深处的动静，一条小艇的轮廓时隐时现。"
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
                        text="涨潮前找到林守潮，看看他怎么样了",
                        beat_id="beat.fog_harbor_rescue",
                    ),
                    SceneObjective(
                        objective_id="objective.fog_harbor.secure_evidence",
                        text="找到能证明有人偷运的东西",
                        beat_id="beat.fog_harbor_smuggling_evidence",
                    ),
                ],
                keeper_notes=[
                    "林守潮不肯再帮他们搬货，被困在这里。完整的名单只在货签的夹层里。",
                    "走近了能看到受潮的货签，还有一盏余温未散的信号灯。三短一长的敲击要玩家去听、去答，才知道里面有人。",
                ],
            ),
        ],
        clues=[
            ScenarioClue(
                clue_id="clue.fog_harbor_footprints",
                title="半串潮湿脚印",
                text=(
                    "码头和钟楼后门的鞋印花纹一样，却在一道干得反常的门槛前断了。"
                ),
                visibility_scope=VisibilityScope.KP_ONLY,
                core_clue_flag=True,
                alternate_paths=["等潮水退下去，露出同样花纹的鞋印", "问周伯去钟楼后门怎么走"],
                fail_forward_text=(
                    "没看出来也不要紧，水退下去，同样花纹的鞋印自己就露出来了。代价是时间：离涨潮又近了一点。"
                ),
                language_preference=LanguagePreference.ZH_CN,
            ),
            ScenarioClue(
                clue_id="clue.fog_harbor_unsent_message",
                title="未寄出的短信",
                text=(
                    "林守潮留下的短信提到第三声钟响和退潮的时刻，还请收信的人去对一对旅店的记录。"
                ),
                visibility_scope=VisibilityScope.KP_ONLY,
                core_clue_flag=True,
                alternate_paths=["检查旅店柜台", "问巡夜邮差沈青送过哪些信"],
                fail_forward_text=(
                    "没人查柜台，沈青会自己提起那封没送到的信，只是不肯说自己走过哪条路。"
                ),
                language_preference=LanguagePreference.ZH_CN,
            ),
            ScenarioClue(
                clue_id="clue.fog_harbor_missing_ledger_page",
                title="第三夜账册缺页",
                text=(
                    "第三夜的登记页被人撕走了，底下的蓝色复写纸还留着午夜过后来客的压痕。"
                ),
                visibility_scope=VisibilityScope.KP_ONLY,
                core_clue_flag=True,
                alternate_paths=["看蓝色复写纸上的压痕", "拿阿岚说的时间去对来客", "请沈青拿自己的交接记录来比"],
                fail_forward_text=(
                    "没看出压痕，就让阿岚在追问下承认：缺页的账册是她锁起来的。"
                ),
                language_preference=LanguagePreference.ZH_CN,
            ),
            ScenarioClue(
                clue_id="clue.fog_harbor_tide_mechanism",
                title="钟锤下的退潮刻度",
                text=(
                    "传动杆上的新铜销连着通往礁岸的钢索，刻度把第三声钟响定在最低潮前二十分钟。钟是人敲的，是给人听的信号。"
                ),
                visibility_scope=VisibilityScope.KP_ONLY,
                core_clue_flag=True,
                alternate_paths=["看传动杆上的磨损", "请周伯讲讲旧钟楼的刻度"],
                fail_forward_text=(
                    "修不明白，下一阵海风也会拉紧钢索、带动刻度盘。代价是能走退潮路的时间又少了一段。"
                ),
                language_preference=LanguagePreference.ZH_CN,
            ),
            ScenarioClue(
                clue_id="clue.fog_harbor_cave_signal",
                title="潮洞中的三短一长",
                text=(
                    "礁岸下的潮洞里传出三短一长的敲击。外面应一声，里面又敲一轮：有人在回答，不是海浪的回声。是谁、怎么样了，要靠近了才知道。"
                ),
                visibility_scope=VisibilityScope.KP_ONLY,
                core_clue_flag=True,
                alternate_paths=["顺着钢索找到礁岸", "最低潮时听洞里的回声"],
                fail_forward_text=(
                    "听不清、找不准方向，林守潮也会趁浪头落下时点亮信号灯。潮洞找得到，只是水涨得更快了。"
                ),
                language_preference=LanguagePreference.ZH_CN,
            ),
            ScenarioClue(
                clue_id="clue.fog_harbor_smuggling_manifest",
                title="受潮货签夹层",
                text=(
                    "小艇货签的夹层里，写着旅店登记的缩写、搬运的日期和收货的暗号。缺页的账册、钟声的信号和偷运的事，在这里连到了一起。"
                ),
                visibility_scope=VisibilityScope.KP_ONLY,
                core_clue_flag=True,
                alternate_paths=["拆开受潮的货签", "请林守潮指出记账用的暗号"],
                fail_forward_text=(
                    "看不懂，林守潮会指给他们看。东西还是拿得到，只是有些字被海水泡没了，以后追查起来范围小一些。"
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
                title="问清最后见过他的人",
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
                                attitude="谨慎地愿意配合",
                                note="对过时间和短信，阿岚开始讲细节了。",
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
                title="账册和钟声对不上",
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
                title="看懂钟楼的信号",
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
                title="拿到偷运的证据",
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
                initial_attitude="戒备",
                tells=[
                    "夜里十点以后进出，都要在柜上写名字。",
                    "这几天钟一响，客人就下来问我几点了。",
                    "沈青每晚都从门口过，他是送信的，你们去问他。",
                ],
                keeper_notes=[
                    "先报时间再说人。缺页的账册是她藏的，她还见过一枚湿纽扣。"
                ],
            ),
            ScenarioNPC(
                npc_id="npc.fog_harbor.zhou",
                name="周伯",
                role="退役灯塔看守",
                initial_attitude="护着旧事，不愿多说",
                tells=[
                    "灯塔我看了三十年，潮水几点来不用翻书。",
                    "钥匙我没有，早交上去了。",
                    "雾大的时候别信眼睛，听水声走。",
                ],
                keeper_notes=["他说自己没有钥匙，却讲得出后门锁芯最近被海盐卡住的样子。"],
            ),
            ScenarioNPC(
                npc_id="npc.fog_harbor.shen",
                name="沈青",
                role="巡夜邮差",
                initial_attitude="愿意帮忙，但很紧张",
                tells=[
                    "我夜里送信，从码头走到钟楼，来回大半个钟头。",
                    "那钟我听见了，每回都差不多是同一个时候。",
                    "这两天雾大，码头上的灯像隔着一层棉花。",
                ],
                keeper_notes=["钟声的事，怎么问他都是一个说法；但他不提自己替林守潮送过短信。"],
            ),
            ScenarioNPC(
                npc_id="npc.fog_harbor.lin",
                name="林守潮",
                role="失踪的潮汐记录员",
                initial_attitude="被困，但还清醒",
                tells=[
                    "潮水要涨了，先带我出去，别的路上说。",
                    "我管记潮位，一天四次，从没漏过。",
                ],
                keeper_notes=[
                    "他不肯再替搬货的人校钟，才被困在潮洞里。名单要等他被救出来才会说。"
                ],
            ),
            ScenarioNPC(
                npc_id="npc.fog_harbor.he",
                name="贺凛",
                role="潮洞搬运头目",
                initial_attitude="敌对，已无退路",
                tells=[
                    "我就是个搬货的，给钱就干活。",
                    "这洞一涨潮就进不来人，你们挑的好时候。",
                ],
                keeper_notes=[
                    "潮洞里才出场。他先吓唬人，再找路跑，不会一上来就动手。"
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
                    "先让沈青到旅店公共厅，问过他愿不愿意。他在柜台拿自己留的交接便笺和复写纸对，因为熟，给一颗奖励骰。夜里走过哪条路，"
                    "他不会说。没查出来，他只说压痕太糊，可以请阿岚拿原册。不等他也行：玩家自己看复写纸，或者拿阿岚说的时间去对。"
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
                    "对上来客的时间以后，沈青愿意照那晚送信的路再走一遍。等他到了钟楼广场，让他拿码头石阶和后门门槛的湿痕来比。"
                    "他只肯说鞋底的花纹，不肯说那晚见了谁。看不清也没关系，玩家还能问周伯，或者等水退。"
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
                    "压痕认不出来。阿岚还在柜台的话，沈青拿自己的便笺跟她换，请她当面看看那一夜的装订线。她可以指出撕走的是哪一页，"
                    "不用说出其他客人的名字。她不肯，沈青就转述她说的换班时间，玩家自己再想办法。"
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
                    "沈青把手按在邮袋上：‘只查退件，不拆别人的信。’他愿意帮忙的话，交班前会从码头值班室拍一封电报，对岸一小时后回。"
                    "等的时候他可以去旅店。查到了退件编号，他才从袋底翻出林守潮没寄出去的短信。没查到，他只说退件一般送回潮线旅店，"
                    "玩家可以去柜台找。"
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
                    "周伯怕有人顺着钢索下礁。先让他看过短信，再拿脚印或缺页的压痕告诉他，有人赶在夜里进出。他肯上楼的话，"
                    "就让他借着灯光比对旧刻度和新铜销。成功了，他才说出第三声钟和最低潮差多久。盐霜挡住了刻线，玩家还能自己看传动杆，"
                    "或者等下一阵风拉紧钢索。"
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
                    "让阿岚看到林守潮请人对记录的那一行。她怕担失职的责任，只肯查时间，不说客人是谁。她亲口答应了，"
                    "就让她拿换班签条去对装订线。查到了，她摊开缺页处的复写纸，指出午夜后才有的第二道签收印。没查到，她只说原册藏在哪儿，"
                    "玩家自己去看。"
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
                    "涨潮之前，调查员把林守潮带出了潮洞，受潮的货签也保住了。那一晚，旧钟楼没有再响。码头和旅店的记录第一次对得上，"
                    "雾港的人开始谈起那些夜里搬走的箱子。"
                ),
                public_follow_up_hook=(
                    "货签上还有一个暗号，指向外港的一间仓库。"
                ),
                keeper_notes=[
                    "镇上这条偷运的线到此为止。之后谁来追究、还有没有别的东西，留给你决定。",
                    "人救出来、货签到手以后，回到安全的地方再收尾，不用再进潮洞。",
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
                    "潮水封住洞口之前，调查员把林守潮带了回来。货签没能读全，是谁借着钟声搬东西，还没有答案。雾港暂时安静了。"
                ),
                public_follow_up_hook="货签上的暗号还没有解开。",
                keeper_notes=[
                    "人救回来了，案子没查完，用这个结局。",
                    "人救出来以后，回到安全的地方再收尾，不用再进潮洞。",
                ],
                required_completed_beat_ids=["beat.fog_harbor_rescue"],
                required_discovered_clue_ids=["clue.fog_harbor_cave_signal"],
            ),
            ScenarioConclusion(
                conclusion_id="conclusion.fog_harbor_late_rescue",
                title="潮后归来",
                outcome=ScenarioConclusionOutcome.PARTIAL,
                public_epilogue=(
                    "退潮的时间已经过了。调查员另想办法，还是把林守潮带了回来。海水带走了一些东西，有些账要过很久才算得清。"
                ),
                public_follow_up_hook="那一晚拖过了潮水，留下的事还没有完。",
                required_completed_beat_ids=["beat.fog_harbor_rescue"],
                required_discovered_clue_ids=["clue.fog_harbor_cave_signal"],
                required_clock_outcome="late",
            ),
            ScenarioConclusion(
                conclusion_id="conclusion.fog_harbor_withdrawal",
                title="雾中撤离",
                outcome=ScenarioConclusionOutcome.ABANDONED,
                public_epilogue=(
                    "渡船离开雾港时，雾还没有散。调查员带走了查到的东西，没有带走答案。身后又响了一声钟。"
                ),
                public_follow_up_hook="雾港的钟还会再响。",
                keeper_notes=["玩家说要走时用这个结局。时间到了不等于他们放弃。"],
                required_completed_beat_ids=["beat.fog_harbor_arrival"],
            ),
        ],
        pressure_clock=ScenarioPressureClock(
            clock_id="clock.fog_harbor_tide", title="离涨潮还有多久",
            resolution_beat_id="beat.fog_harbor_rescue", deadline_minutes=180,
            warning_remaining_minutes=30,
            urgent_guidance="潮路快断了。提醒玩家：接着找证据，还是先救人？没拿到的线索，别处还能找到。",
            overdue_guidance="原来那条路走不了了。等下一次退潮、另想办法，还是离开，让玩家选。人是死是活，由你定。",
        ),
        language_preference=LanguagePreference.ZH_CN,
    )


def fog_harbor_bells_payload() -> dict[str, Any]:
    return build_fog_harbor_bells_scenario().model_dump(mode="json")
