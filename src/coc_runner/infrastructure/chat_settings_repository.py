from __future__ import annotations

from pydantic import BaseModel
from sqlalchemy.orm import Session, sessionmaker

from coc_runner.application.chat_runner import ChatConfiguration
from coc_runner.application.chat_table import ChatMemory
from coc_runner.infrastructure.models import ChatSettingRecord


class SqlAlchemyChatSettings:
    def __init__(self, session_factory: sessionmaker[Session]) -> None:
        self._session_factory = session_factory

    def _get[Body: BaseModel](self, key: str, kind: type[Body]) -> Body:
        with self._session_factory() as db:
            record = db.get(ChatSettingRecord, key)
        try:
            return kind.model_validate_json(record.body_json) if record else kind()
        except ValueError:  # Written by another version: start again rather than stop the program.
            return kind()

    def _put(self, key: str, body: BaseModel) -> None:
        with self._session_factory.begin() as db:
            db.merge(ChatSettingRecord(setting_id=key, body_json=body.model_dump_json()))

    def load(self) -> ChatMemory:
        return self._get("rooms", ChatMemory)

    def save(self, memory: ChatMemory) -> None:
        self._put("rooms", memory)

    def configuration(self) -> ChatConfiguration:
        return self._get("line", ChatConfiguration)

    def configure(self, configuration: ChatConfiguration) -> None:
        self._put("line", configuration)
