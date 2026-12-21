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
MAX_SCENE_CLUE_ROUTES = 4
MAX_SCENE_CLUE_ROUTE_SIZE = 8
MAX_SCENE_CLUE_ROUTES_TEXT = 160
MAX_ADDITIONAL_CLUE_SOURCES = 2
MAX_CLUE_METHOD_LENGTH = 400
MAX_CLUE_HANDOUT_LENGTH = 2000
MAX_INSERT_TITLE = 80
INSERT_FIELDS = {
    "insert_title": MAX_INSERT_TITLE, "insert_text": MAX_CLUE_HANDOUT_LENGTH,
    "insert_requires_clue": len(str(ROW_LIMITS["clue"])), "insert_day": 4, "insert_time": 5,
    "insert_revised_text": MAX_CLUE_HANDOUT_LENGTH,
    "insert_language": 40, "insert_minimum": 3, "insert_interpreters": 64,
    "insert_study_scene": len(str(ROW_LIMITS["scene"])), "insert_study_minutes": 4,
    "insert_study_difficulty": 7, "insert_study_extra_minutes": 4,
}
# The archive keeps a single rendered copy, including the page title and separators.
MAX_ARCHIVED_HANDOUT_LENGTH = 2 * MAX_CLUE_HANDOUT_LENGTH + MAX_INSERT_TITLE + 16
MAX_ADDITIONAL_CLUE_SOURCES_TEXT = MAX_ADDITIONAL_CLUE_SOURCES * (MAX_CLUE_METHOD_LENGTH + 8)
MAX_PERSONAL_ENDING_GROUP = 80
