from __future__ import annotations

from sqlalchemy import update
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from sqlalchemy.orm import Session, sessionmaker

from coc_runner.application.local_ai_configuration import LocalAIConfiguration, SavedLocalAIConfiguration
from coc_runner.domain.errors import ConflictError
from coc_runner.infrastructure.models import LocalAIConfigurationRecord


class SqlAlchemyLocalAIConfigurationRepository:
    def __init__(self, session_factory: sessionmaker[Session]) -> None:
        self._session_factory = session_factory

    def get(self) -> SavedLocalAIConfiguration | None:
        with self._session_factory() as db:
            record = db.get(LocalAIConfigurationRecord, "local-ai")
            if record is None:
                return None
            try:
                configuration = LocalAIConfiguration.model_validate_json(record.configuration_json)
                valid = True
            except ValueError:
                configuration, valid = LocalAIConfiguration(), False
            return SavedLocalAIConfiguration(revision=max(0, record.revision), configuration=configuration,
                                             configuration_valid=valid)

    def save(self, expected_revision: int, configuration: LocalAIConfiguration) -> SavedLocalAIConfiguration:
        try:
            with self._session_factory.begin() as db:
                if expected_revision == 0:
                    db.add(LocalAIConfigurationRecord(
                        setting_id="local-ai", revision=1, configuration_json=configuration.model_dump_json(),
                    ))
                    db.flush()
                else:
                    result = db.execute(update(LocalAIConfigurationRecord).where(
                        LocalAIConfigurationRecord.setting_id == "local-ai",
                        LocalAIConfigurationRecord.revision == expected_revision,
                    ).values(revision=expected_revision + 1, configuration_json=configuration.model_dump_json()))
                    if result.rowcount != 1:
                        raise ConflictError("设置在别的页面改过了，请重新打开。")
            return SavedLocalAIConfiguration(revision=expected_revision + 1, configuration=configuration)
        except IntegrityError as exc:
            raise ConflictError("设置在别的页面改过了，请重新打开。") from exc
        except SQLAlchemyError as exc:
            raise ValueError("设置没有存上，请检查磁盘空间。") from exc
