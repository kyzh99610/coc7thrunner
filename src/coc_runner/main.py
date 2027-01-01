from __future__ import annotations

from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from fastapi.exceptions import RequestValidationError
from fastapi.responses import RedirectResponse
from sqlalchemy.engine import make_url

from starlette.exceptions import HTTPException

from coc_runner.api.exception_handlers import (
    missing_page_handler, request_validation_exception_handler, stored_session_unreadable_handler,
    unexpected_error_handler,
)
from coc_runner.domain.errors import StoredSessionUnreadable
from coc_runner.api.lan_investigator_access import LanInvestigatorAccess
from coc_runner.api.local_web_trust import (
    LocalWebTrustBoundaryMiddleware,
    workspace_cookie_namespace,
)
from coc_runner.api.dependencies import set_local_llm_service
from coc_runner.api.web_app_assets import router as web_app_assets_router
from coc_runner.api.web_problems import explain_in_words
from coc_runner.api.web_live_table import InPlaceRedirectMiddleware, router as live_table_router
from coc_runner.api.routes.auto_table import player_router as auto_table_player_router, router as auto_table_router
from coc_runner.api.routes.reading_room import router as reading_room_router
from coc_runner.api.routes.table_talk import player_router as table_talk_player_router, router as table_talk_router
from coc_runner.api.routes.health import router as health_router
from coc_runner.api.routes.host_access import router as host_access_router
from coc_runner.api.routes.knowledge import router as knowledge_router
from coc_runner.api.routes.web_app import router as web_app_router
from coc_runner.api.dnd.routes import router as dnd_router
from coc_runner.api.routes.keeper_turn_draft import router as keeper_turn_draft_router
from coc_runner.api.routes.chat_settings import router as chat_settings_router
from coc_runner.api.routes.local_ai_configuration import router as local_ai_configuration_router
from coc_runner.api.routes.scenario_authoring import router as scenario_authoring_router
from coc_runner.api.routes.scenario_follow_up import router as scenario_follow_up_router
from coc_runner.api.routes.scenario_workcopies import router as scenario_workcopies_router
from coc_runner.api.routes.investigator_creation import router as investigator_creation_router
from coc_runner.api.routes.investigator_workcopies import router as investigator_workcopies_router
from coc_runner.api.routes.session_records import router as session_records_router
from coc_runner.api.routes.npc_schedule import router as npc_schedule_router
from coc_runner.api.routes.timed_plot import router as timed_plot_router
from coc_runner.api.routes.npc_investigation import router as npc_investigation_router
from coc_runner.api.routes.mcp import router as mcp_router
from coc_runner.api.routes.rules import router as rules_router
from coc_runner.api.routes.rules_page import router as rules_page_router
from coc_runner.api.routes.sessions import router as sessions_router
from coc_runner.application.auto_table_runner import AutoTableRunner
from coc_runner.application.reading_room import ReadingRoom
from coc_runner.application.dice_execution import (
    DiceStyleExecutionBackend,
    DiceStyleSubprocessClient,
    build_default_dice_style_subprocess_command,
)
from coc_runner.application.knowledge_service import KnowledgeService
from coc_runner.application.investigator_rolls import InvestigatorRollService
from coc_runner.application.investigator_workcopy_service import InvestigatorWorkCopyService
from coc_runner.infrastructure.investigator_workcopy_repository import (
    SqlAlchemyInvestigatorWorkCopyRepository, investigator_roll_secret,
)
from coc_runner.application.local_llm_service import (
    build_local_llm_service_from_settings,
)
from coc_runner.application.session_service import SessionService
from coc_runner.application.keeper_turn_draft import KeeperTurnDraftService
from coc_runner.application.chat_runner import ChatRunner
from coc_runner.application.dnd_auto_runner import DndTableRunner
from coc_runner.application.local_ai_configuration import LocalAIConfigurationService
from coc_runner.infrastructure.chat_connectors import TROUBLE as CHAT_TROUBLE, ChatTrouble, chat_connector
from coc_runner.infrastructure.chat_settings_repository import SqlAlchemyChatSettings
from coc_runner.infrastructure.local_ai_configuration_repository import SqlAlchemyLocalAIConfigurationRepository
from coc_runner.application.session_role_access import SessionRoleAccessService
from coc_runner.application.scenario_workcopy_service import ScenarioWorkCopyService
from coc_runner.infrastructure.scenario_workcopy_repository import SqlAlchemyScenarioWorkCopyRepository
from coc_runner.config import Settings, get_settings
from coc_runner.infrastructure.campaign_database_use import (
    CampaignDatabaseUseError, campaign_database_use, managed_campaign_database,
)
from coc_runner.dnd.service import DndService
from coc_runner.infrastructure.database import Database
from coc_runner.infrastructure.dnd_tables import SqlAlchemyDndTables
from coc_runner.infrastructure.knowledge_repositories import SqlAlchemyKnowledgeRepository
from coc_runner.infrastructure.repositories import SqlAlchemySessionRepository
from coc_runner.infrastructure.session_role_access_repository import (
    SqlAlchemySessionRoleAccessRepository,
)


def create_app(settings: Settings | None = None, *, investigator_guest: LanInvestigatorAccess | None = None) -> FastAPI:
    runtime_settings = settings or get_settings()
    if investigator_guest:
        url = make_url(runtime_settings.db_url)
        local_db = Path(url.database) if url.database else None
        if (url.drivername != "sqlite" or url.query
                or local_db is None or not local_db.is_absolute() or not local_db.is_file()
                or local_db.parts[-2:] != ("local-data", "campaigns.sqlite")
                or local_db.resolve() != local_db):
            raise ValueError("玩家入口只可使用启动器已创建的本地团存档。")
        if local_db.stat().st_nlink != 1:
            raise ValueError("玩家入口不能使用历史正式数据库的别名。")
        runtime_settings = runtime_settings.model_copy(update={
            "local_llm_enabled": False, "local_llm_base_url": None, "local_llm_api_key": None,
            "dice_backend_mode": "local",
        })
    database = Database(runtime_settings.db_url)
    dice_execution_backend = None
    if runtime_settings.dice_backend_mode == "dice_style_subprocess":
        dice_execution_backend = DiceStyleExecutionBackend(
            client=DiceStyleSubprocessClient(
                command=build_default_dice_style_subprocess_command(
                    list(runtime_settings.dice_style_provider_command) or None
                ),
                timeout_seconds=runtime_settings.dice_subprocess_timeout_seconds,
            )
        )

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        database.create_all()
        session_repository = SqlAlchemySessionRepository(database.session_factory)
        knowledge_repository = SqlAlchemyKnowledgeRepository(database.session_factory)
        app.state.session_role_access = SessionRoleAccessService(
            SqlAlchemySessionRoleAccessRepository(database.session_factory)
        )
        if investigator_guest and not app.state.session_role_access.is_protected(investigator_guest.session_id):
            raise ValueError("找不到这个团，或者它没有加入码。")
        app.state.dnd = DndService(SqlAlchemyDndTables(database.session_factory), app.state.session_role_access)
        app.state.session_service = SessionService(
            session_repository,
            knowledge_repository=knowledge_repository,
            dice_execution_backend=dice_execution_backend,
            default_language=runtime_settings.default_language,
            behavior_memory_limit=runtime_settings.behavior_memory_limit,
            session_role_protected=app.state.session_role_access.is_protected,
        )
        app.state.scenario_workcopy_service = ScenarioWorkCopyService(
            SqlAlchemyScenarioWorkCopyRepository(database.session_factory)
        )
        app.state.knowledge_service = KnowledgeService(
            knowledge_repository,
            default_language=runtime_settings.default_language,
        )
        app.state.local_llm_service = build_local_llm_service_from_settings(
            runtime_settings
        )
        app.state.local_ai_configuration = LocalAIConfigurationService(
            SqlAlchemyLocalAIConfigurationRepository(database.session_factory), runtime_settings,
        )
        if not investigator_guest:
            app.state.local_ai_configuration.synchronize(lambda llm: set_local_llm_service(app, llm))
            app.state.session_service.auto_tables = AutoTableRunner(
                app.state.session_service, lambda: app.state.local_llm_service)
            app.state.dnd_auto = DndTableRunner(app.state.dnd, lambda: app.state.local_llm_service)
            app.state.chat = ChatRunner(
                app.state.session_service, SqlAlchemyChatSettings(database.session_factory), chat_connector, ChatTrouble, CHAT_TROUBLE,
                explain=explain_in_words)
            app.state.reading_room = ReadingRoom(lambda: app.state.local_llm_service)
            app.state.chat.start()  # Does nothing until the host has chosen a way in.
        app.state.keeper_turn_draft_service = KeeperTurnDraftService(app.state.session_service)
        app.state.investigator_rolls = InvestigatorRollService(
            secret=investigator_roll_secret(database.session_factory),
        )
        app.state.investigator_workcopy_service = InvestigatorWorkCopyService(
            SqlAlchemyInvestigatorWorkCopyRepository(database.session_factory),
            app.state.investigator_rolls,
        )
        app.state.settings = runtime_settings
        try:
            yield
        finally:
            if not investigator_guest:
                app.state.chat.close()
                app.state.reading_room.close()
            if runner := getattr(app.state, "dnd_auto", None):
                runner.close()
            if runner := app.state.session_service.auto_tables:
                runner.close()

    @asynccontextmanager
    async def campaign_lifespan(app: FastAPI):
        campaign_db = managed_campaign_database(runtime_settings.db_url)
        if campaign_db is None:
            try:
                async with lifespan(app):
                    yield
            finally:
                database.engine.dispose()
            return
        try:
            with campaign_database_use(campaign_db):
                try:
                    async with lifespan(app):
                        yield
                finally:
                    database.engine.dispose()
        except CampaignDatabaseUseError as exc:
            message = (
                "本地团正在恢复，请等启动器完成后再试。" if str(exc) == "campaign_in_use"
                else "看不出存档是不是正被别的程序占用，所以没有启动。"
            )
            raise ValueError(message) from exc

    docs = {"openapi_url": None, "docs_url": None, "redoc_url": None} if investigator_guest else {}
    app = FastAPI(title=runtime_settings.app_name, lifespan=campaign_lifespan, **docs)
    namespace = workspace_cookie_namespace(runtime_settings.db_url)
    app.state.local_cookie_namespace = (
        f"{namespace}:lan-player:{investigator_guest.session_id}" if investigator_guest else namespace
    )
    app.add_middleware(
        LocalWebTrustBoundaryMiddleware,
        enforce_session_roles=True,
        cookie_namespace=app.state.local_cookie_namespace,
        investigator_guest=investigator_guest,
    )
    app.add_middleware(InPlaceRedirectMiddleware)
    app.add_exception_handler(
        RequestValidationError,
        request_validation_exception_handler,
    )
    app.add_exception_handler(StoredSessionUnreadable, stored_session_unreadable_handler)
    app.add_exception_handler(HTTPException, missing_page_handler)
    app.add_exception_handler(Exception, unexpected_error_handler)
    app.include_router(web_app_assets_router)
    app.include_router(live_table_router)
    app.include_router(auto_table_player_router)
    app.include_router(table_talk_player_router)
    if investigator_guest:
        app.include_router(web_app_router)
        app.include_router(session_records_router)
        app.include_router(dnd_router)
        return app
    app.add_api_route("/", lambda: RedirectResponse("/app/sessions"), include_in_schema=False)
    app.include_router(host_access_router)
    app.include_router(health_router)
    app.include_router(sessions_router)
    app.include_router(web_app_router)
    app.include_router(dnd_router)
    app.include_router(keeper_turn_draft_router)
    app.include_router(auto_table_router)
    app.include_router(table_talk_router)
    app.include_router(local_ai_configuration_router)
    app.include_router(chat_settings_router)
    app.include_router(reading_room_router)
    app.include_router(scenario_authoring_router)
    app.include_router(scenario_follow_up_router)
    app.include_router(scenario_workcopies_router)
    app.include_router(investigator_workcopies_router)
    app.include_router(investigator_creation_router)
    app.include_router(session_records_router)
    app.include_router(npc_schedule_router)
    app.include_router(timed_plot_router)
    app.include_router(npc_investigation_router)
    app.include_router(knowledge_router)
    app.include_router(rules_router)
    app.include_router(rules_page_router)
    app.include_router(mcp_router)
    return app
