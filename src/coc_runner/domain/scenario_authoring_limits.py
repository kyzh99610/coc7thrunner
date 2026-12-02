"""Shared bounds for authored modules, incomplete workcopies and their editor."""

from coc_runner.domain.scenario_investigator_tracks import MAX_INVESTIGATOR_TRACKS

ROW_LIMITS = {"scene": 32, "clue": 64, "npc": 32, "ending": 16, "schedule": 128, "timed": 128, "search": 64,
              "result": 32, "track": MAX_INVESTIGATOR_TRACKS}
MAX_CONTENT_BYTES = 256 * 1024
MAX_TIMED_EVENT_REFERENCES_TEXT = 640
MAX_OUTCOME_REFERENCES_TEXT = 160
MAX_ENDING_OUTCOME_ROUTES = 4
MAX_ENDING_OUTCOME_ROUTE_SIZE = 8
MAX_ENDING_OUTCOME_ROUTES_TEXT = 160
MAX_SCENE_CLUE_ROUTES = 4
MAX_SCENE_CLUE_ROUTE_SIZE = 8
MAX_SCENE_CLUE_ROUTES_TEXT = 160
MAX_PERSONAL_ENDING_GROUP = 80
