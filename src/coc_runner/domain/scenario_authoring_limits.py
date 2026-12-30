"""Shared bounds for authored modules, incomplete workcopies and their editor."""

from coc_runner.domain.case_ties import MAX_CASE_TIES
from coc_runner.domain.scenario_investigator_tracks import MAX_INVESTIGATOR_TRACKS

ROW_LIMITS = {"scene": 32, "clue": 64, "npc": 32, "ending": 16, "schedule": 128, "timed": 128, "search": 64,
              "result": 32, "track": MAX_INVESTIGATOR_TRACKS, "shared": MAX_INVESTIGATOR_TRACKS,
              "tie": MAX_CASE_TIES}
MAX_CONTENT_BYTES = 256 * 1024
MAX_TIMED_EVENT_REFERENCES_TEXT = 640
MAX_OUTCOME_REFERENCES_TEXT = 160
MAX_ENDING_OUTCOME_ROUTES = 4
MAX_ENDING_OUTCOME_ROUTE_SIZE = 8
MAX_ENDING_OUTCOME_ROUTES_TEXT = 160
MAX_ENDING_AFTERWORDS = 8
MAX_AFTERWORD_LENGTH = 400
MAX_AFTERWORDS_TEXT = MAX_ENDING_AFTERWORDS * (MAX_AFTERWORD_LENGTH + 5)
MAX_SCENE_CLUE_ROUTES = 4
MAX_SCENE_CLUE_ROUTE_SIZE = 8
MAX_SCENE_CLUE_ROUTES_TEXT = 160
MAX_ADDITIONAL_CLUE_SOURCES = 2
MAX_CLUE_METHOD_LENGTH = 400
MAX_CLUE_HANDOUT_LENGTH = 2000
MAX_INSERT_TITLE = 80
MAX_OBSERVATIONS = 6
MAX_SCENE_MOMENTS = 6
MAX_MOMENT_TEXT = 240
MAX_MOMENT_LINES = MAX_SCENE_MOMENTS * (MAX_MOMENT_TEXT + 13)
EXTRA_EDITIONS = range(3, MAX_OBSERVATIONS + 1)
OBSERVATION_FIELDS = {
    "insert_observation_scene": len(str(ROW_LIMITS["scene"])),
    **{f"insert_v{n}_{key}": limit for n in EXTRA_EDITIONS
       for key, limit in (("day", 4), ("time", 5), ("text", MAX_CLUE_HANDOUT_LENGTH))},
}
INSERT_FIELDS = {
    "insert_title": MAX_INSERT_TITLE, "insert_text": MAX_CLUE_HANDOUT_LENGTH,
    "insert_requires_clue": len(str(ROW_LIMITS["clue"])), "insert_day": 4, "insert_time": 5,
    "insert_revised_text": MAX_CLUE_HANDOUT_LENGTH,
    "insert_language": 40, "insert_minimum": 3, "insert_interpreters": 64,
    "insert_study_scene": len(str(ROW_LIMITS["scene"])), "insert_study_minutes": 4,
    "insert_study_difficulty": 7, "insert_study_extra_minutes": 4,
    **OBSERVATION_FIELDS,
}
# One original plus the observer's own dated copies, not the entire schedule.
MAX_ARCHIVED_HANDOUT_LENGTH = MAX_CLUE_HANDOUT_LENGTH + MAX_INSERT_TITLE + 16 + MAX_OBSERVATIONS * (MAX_CLUE_HANDOUT_LENGTH + 80)
MAX_ADDITIONAL_CLUE_SOURCES_TEXT = MAX_ADDITIONAL_CLUE_SOURCES * (MAX_CLUE_METHOD_LENGTH + 8)
MAX_PERSONAL_ENDING_GROUP = 80
