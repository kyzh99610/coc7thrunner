from __future__ import annotations

import hashlib
import hmac
import os
import re
import secrets
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import unquote, urlsplit

from fastapi import Request
from fastapi.responses import JSONResponse, RedirectResponse, Response
from sqlalchemy.engine import make_url
from starlette.middleware.base import BaseHTTPMiddleware, RequestResponseEndpoint

from coc_runner.api.host_access import LONG_COOKIE_SECONDS, is_host
from coc_runner.api.web_navigation import seen_by_keeper
from coc_runner.application.session_role_access import SessionRoleAccessService
from coc_runner.api.lan_investigator_access import LanInvestigatorAccess, valid_player_form
from coc_runner.api.web_app_assets import ASSET_PREFIX
from coc_runner.api.web_app_layout import game_on_table, render_message_page
from coc_runner.table_address import game_at, table_path
from coc_runner.toolbox.mcp import MCP_PATH


LOCAL_CONTEXT_COOKIE = "coc_runner_local_context"
LOCAL_PROOF_COOKIE_PREFIX = "coc_runner_local_proof_"
LOCAL_CAPABILITY_MAX_AGE_SECONDS = 8 * 60 * 60
SESSION_ROLE_COOKIE_MAX_AGE_SECONDS = LONG_COOKIE_SECONDS
_SAFE_METHODS = frozenset({"GET", "HEAD", "OPTIONS"})
_SESSION_PATH = re.compile(
    r"^/(?:(?:app/)?sessions|app/dnd)/(?P<session_id>[^/?#]+)(?:/|$)"
)
_INVESTIGATOR_PATH = re.compile(
    r"^/app/(?:sessions/[^/?#]+/investigator|dnd/[^/?#]+/player)/(?P<actor_id>[^/?#]+)(?:/|$)"
)
_JOIN_PATH = re.compile(r"^/app/(?:sessions|dnd)/[^/?#]+/join$")
_KEEPER_GLOBAL_PREFIXES = (
    "/app/scenarios/",
    "/app/knowledge",
    "/app/rules",
    "/rules/",
    "/knowledge/",
    "/app/investigators/",
)
_KEEPER_GLOBAL_PATHS = frozenset(
    {
        "/app/setup",
        "/app/dnd/new",
        "/app/dnd/new/file",
        "/sessions/start",
        "/sessions/import",
        "/app/local-ai",
        "/app/chat",
    }
)
_SETUP_PATHS = frozenset(
    {
        "/app/setup",
        "/app/dnd/new",
        "/app/dnd/new/file",
        "/sessions/start",
        "/sessions/import",
    }
)
_LOOPBACK_HOSTS = frozenset({"127.0.0.1", "localhost", "::1"})


@dataclass(frozen=True, slots=True)
class LocalTrustScope:
    value: str


def local_trust_scope_for_path(path: str) -> LocalTrustScope:
    # Explicit setup endpoints must take precedence over the generic session route.
    if path in _SETUP_PATHS:
        return LocalTrustScope(value="setup")
    match = _SESSION_PATH.match(path)
    if match is not None:
        return LocalTrustScope(
            value=f"session:{unquote(match.group('session_id'))}"
        )
    return LocalTrustScope(value="general")


def workspace_cookie_namespace(db_url: str) -> str:
    url = make_url(db_url)
    if url.get_backend_name() == "sqlite":
        if not url.database or url.database == ":memory:":
            return secrets.token_hex(16)
        if not url.database.startswith("file:"):
            path = Path(url.database).resolve()
            identity = os.path.normcase(str(path))
        else:
            identity = url.render_as_string(hide_password=True)
    else:
        identity = url.set(password=None).render_as_string(hide_password=True)
    return hashlib.sha256(f"local-workspace-v1:{identity}".encode("utf-8")).hexdigest()[:24]


def local_context_cookie_name(
    *, origin: str | None = None, namespace: str | None = None,
) -> str:
    if origin is None:
        return LOCAL_CONTEXT_COOKIE
    suffix = hashlib.sha256(f"{namespace or ''}:{origin}".encode()).hexdigest()[:16]
    return f"{LOCAL_CONTEXT_COOKIE}_{suffix}"


def local_trust_proof_cookie_name(
    scope: LocalTrustScope | str, *, origin: str | None = None, namespace: str | None = None,
) -> str:
    value = scope.value if isinstance(scope, LocalTrustScope) else scope
    if origin is not None:
        value = f"{namespace or ''}:{origin}:{value}"
    suffix = hashlib.sha256(value.encode("utf-8")).hexdigest()[:16]
    return f"{LOCAL_PROOF_COOKIE_PREFIX}{suffix}"


def session_role_cookie_name(session_id: str, *, namespace: str | None = None) -> str:
    value = f"{namespace}:{session_id}" if namespace else session_id
    suffix = hashlib.sha256(value.encode("utf-8")).hexdigest()[:16]
    return f"coc_runner_session_role_{suffix}"


def session_role_cookie_name_for_request(request: Request, session_id: str) -> str:
    return session_role_cookie_name(
        session_id, namespace=getattr(request.state, "local_cookie_namespace", None),
    )


def session_role_cookie_value(request: Request, session_id: str) -> str:
    key = session_role_cookie_name_for_request(request, session_id)
    value = request.cookies.get(key, "")
    if value:
        return value
    migrations = getattr(request.state, "local_role_cookie_migrations", {})
    return migrations.get(session_id, "")


def set_session_role_cookie(
    response: Response,
    *,
    access: SessionRoleAccessService,
    request: Request,
    session_id: str,
    role: str,
    secure: bool,
    issued_code: str | None = None,
) -> Response:
    if issued_code is None:
        old_role, _, old_code = session_role_cookie_value(
            request, session_id,
        ).rpartition(".")
        # Ordinary responses cannot grant a credential issued by a later rotation.
        issued_code = (
            old_code if old_role == role and re.fullmatch(r"[0-9a-f]{64}", old_code)
            else access.initial_code_for(session_id, role)
        )
    response.set_cookie(
        session_role_cookie_name_for_request(request, session_id),
        f"{role}.{issued_code}",
        max_age=SESSION_ROLE_COOKIE_MAX_AGE_SECONDS,
        httponly=True,
        secure=secure,
        samesite="strict",
        path="/",
    )
    response.headers["Cache-Control"] = "no-store"
    response.headers["Referrer-Policy"] = "no-referrer"
    return response


def session_role_from_request(
    request: Request,
    access: SessionRoleAccessService,
    session_id: str,
    *,
    migrate_legacy: bool = True,
) -> str | None:
    key = session_role_cookie_name_for_request(request, session_id)
    value = request.cookies.get(key)
    if (
        migrate_legacy
        and value is None
        and key != session_role_cookie_name(session_id)
        and request.method.upper() in _SAFE_METHODS
    ):
        legacy = request.cookies.get(session_role_cookie_name(session_id), "")
        old_role, _, old_code = legacy.rpartition(".")
        if old_role and access.verify_code(session_id, old_role, old_code):
            migrations = getattr(request.state, "local_role_cookie_migrations", {})
            migrations[session_id] = legacy
            request.state.local_role_cookie_migrations = migrations
            value = legacy
    role, separator, code = (value or "").rpartition(".")
    if separator and role and access.verify_code(session_id, role, code):
        return role
    return "keeper" if is_host(request) and access.is_protected(session_id) else None


def previous_session_role_for_join(
    request: Request, access: SessionRoleAccessService, *, session_id: str, previous_session_id: str,
) -> str | None:
    if not getattr(request.state, "investigator_guest", False):
        return session_role_from_request(request, access, previous_session_id)
    namespace = getattr(request.state, "local_cookie_namespace", None)
    suffix = f":lan-player:{session_id}"
    if not isinstance(namespace, str) or not namespace.endswith(suffix):
        return None
    previous_namespace = f"{namespace.removesuffix(suffix)}:lan-player:{previous_session_id}"
    key = session_role_cookie_name(previous_session_id, namespace=previous_namespace)
    # Accept evidence of the prior role only here; never expand the gateway's route scope.
    role, separator, code = request.cookies.get(key, "").rpartition(".")
    return role if separator and role and access.verify_code(previous_session_id, role, code) else None


def clear_session_role_cookie(
    response: Response,
    *,
    request: Request,
    access: SessionRoleAccessService,
    session_id: str,
) -> None:
    key = session_role_cookie_name_for_request(request, session_id)
    keys = {key}
    legacy_key = session_role_cookie_name(session_id)
    legacy_role, _, legacy_code = request.cookies.get(legacy_key, "").rpartition(".")
    if legacy_role and access.verify_code(session_id, legacy_role, legacy_code):
        keys.add(legacy_key)
    for name in keys:
        response.delete_cookie(
            name, path="/", httponly=True, samesite="strict",
            secure=request.url.scheme == "https",
        )


def has_local_keeper_access(request: Request, access: SessionRoleAccessService) -> bool:
    return any(
        session_role_from_request(request, access, session_id) == "keeper"
        for session_id in access.protected_session_ids()
    )


class LocalWebTrustBoundaryMiddleware(BaseHTTPMiddleware):
    """Protect real localhost mutations with same-origin, process-local capabilities."""

    def __init__(
        self,
        app,
        *,
        signing_secret: bytes | None = None,
        enforce_session_roles: bool = False,
        cookie_namespace: str | None = None,
        investigator_guest: LanInvestigatorAccess | None = None,
    ) -> None:
        super().__init__(app)
        self._signing_secret = signing_secret or secrets.token_bytes(32)
        self._enforce_session_roles = enforce_session_roles
        self._cookie_namespace = cookie_namespace
        self._investigator_guest = investigator_guest

    async def dispatch(
        self,
        request: Request,
        call_next: RequestResponseEndpoint,
    ) -> Response:
        host = _request_host(request)
        guest = self._investigator_guest
        game_on_table.set(game_at(request.url.path))
        if guest is not None:
            if not guest.accepts_connection(request):
                return _rejection_response(request, code="investigator_guest_untrusted_connection",
                                           message="请用主持人发给你的链接进来。")
            if request.url.path == "/app/sessions" and request.method == "GET":
                return RedirectResponse(guest.join_path, status_code=303, headers={
                    "Cache-Control": "no-store", "Referrer-Policy": "no-referrer",
                })
            if not guest.allows(request) or request.query_params.getlist("session_id"):
                return _rejection_response(request, code="investigator_guest_scope",
                                           message="玩家入口只能打开现在这个团。", join_href=guest.join_path)
            request.state.investigator_guest = True
        elif _is_in_process_test_request(request, host):
            return await call_next(request)
        elif host not in _LOOPBACK_HOSTS:
            return _rejection_response(
                request,
                code="local_web_untrusted_host",
                message="请从启动器打开页面。",
            )

        if request.url.path.startswith(ASSET_PREFIX) and request.method == "GET":
            return await call_next(request)
        if guest is None and (request.url.path == MCP_PATH or request.url.path.startswith(f"{MCP_PATH}/")):
            # Programs on this computer call it, without a page or cookies. It only knows rules and dice, nothing of any table.
            if (origin := request.headers.get("origin")) is not None and urlsplit(origin).hostname not in _LOOPBACK_HOSTS:
                return _rejection_response(request, code="local_web_untrusted_origin", message="只有这台电脑上的程序能用。")
            return await call_next(request)

        request.state.local_cookie_namespace = self._cookie_namespace
        origin_host = f"[{host}]" if ":" in host else host
        port = request.url.port or _default_port(request.url.scheme)
        request.state.local_cookie_origin = f"{request.url.scheme}://{origin_host}:{port}"

        scope = local_trust_scope_for_path(request.url.path)
        if self._enforce_session_roles or guest is not None:
            global_role_error = self._global_role_error(request)
            if global_role_error is not None:
                return global_role_error
            if scope.value.startswith("session:"):
                role_error = self._session_role_error(request, scope)
                if role_error is not None:
                    return role_error
            query_session_ids = request.query_params.getlist("session_id")
            if query_session_ids:
                if (
                    len(query_session_ids) != 1
                    or not query_session_ids[0]
                    or len(query_session_ids[0]) > 80
                ):
                    return _rejection_response(
                        request,
                        code="session_role_invalid_scope",
                        message="没有找到这个团。",
                    )
                role_error = self._session_role_error(
                    request,
                    LocalTrustScope(f"session:{query_session_ids[0]}"),
                    require_keeper=True,
                )
                if role_error is not None:
                    return role_error
        if request.method.upper() not in _SAFE_METHODS:
            origin_error = _same_origin_error(request, host)
            if origin_error is not None:
                return _rejection_response(
                    request,
                    code="local_web_untrusted_origin",
                    message=origin_error,
                )
            if not self._has_valid_capability(request, scope):
                return _rejection_response(
                    request,
                    code="local_web_capability_invalid",
                    message="页面放得太久，刚才没有提交成功。请返回上一页，刷新后再试。",
                )
            if guest is not None and not await valid_player_form(request):
                return _rejection_response(request, code="investigator_guest_invalid_form",
                                           message="这次提交读不出来，请回到页面重新填。")

        context_id, context_cookie = self._resolve_context_for_safe_request(request)
        response = await call_next(request)
        self._migrate_role_cookies(request, response)
        created_session_id = getattr(request.state, "session_role_created_id", None)
        if isinstance(created_session_id, str):
            response = set_session_role_cookie(
                response,
                access=request.app.state.session_role_access,
                request=request,
                session_id=created_session_id,
                role="keeper",
                secure=request.url.scheme == "https",
            )
        if request.method.upper() in _SAFE_METHODS:
            self._set_capability_cookies(
                response,
                request=request,
                context_id=context_id,
                context_cookie=context_cookie,
                scope=scope,
            )
        if guest is not None:
            response.headers["Cache-Control"] = "no-store"
            # A same-origin POST can return a fresh form (for example, after a mistyped join code).
            # Do not turn its next submission into Origin: null; cross-origin referrers stay off.
            explicit_same_origin_html = (
                response.headers.get("content-type", "").split(";", 1)[0] == "text/html"
                and response.headers.get("Referrer-Policy") == "same-origin"
            )
            if not explicit_same_origin_html:
                response.headers["Referrer-Policy"] = "no-referrer"
            response.headers["X-Frame-Options"] = "DENY"
            response.headers["X-Content-Type-Options"] = "nosniff"
        return response

    @staticmethod
    def _global_role_error(request: Request) -> Response | None:
        path = request.url.path
        if path not in _KEEPER_GLOBAL_PATHS and not path.startswith(
            _KEEPER_GLOBAL_PREFIXES
        ):
            return None
        access: SessionRoleAccessService | None = getattr(
            request.app.state, "session_role_access", None
        )
        if access is None:
            return _rejection_response(
                request,
                code="session_role_unavailable",
                message="暂时没法确认你是不是主持人。重新打开程序再试。",
            )
        if not access.protected_session_ids() or has_local_keeper_access(request, access):
            return None
        return _rejection_response(
            request,
            code="local_keeper_role_required",
            message="这里只有主持人能看。请从启动器打开，或者先用主持人的加入码进入。",
        )

    @staticmethod
    def _session_role_error(
        request: Request,
        scope: LocalTrustScope,
        *,
        require_keeper: bool = False,
    ) -> Response | None:
        guest = getattr(request.state, "investigator_guest", False)
        if not guest and not require_keeper and _JOIN_PATH.fullmatch(request.url.path):
            return None
        access: SessionRoleAccessService | None = getattr(
            request.app.state, "session_role_access", None
        )
        if access is None:
            return _rejection_response(
                request,
                code="session_role_unavailable",
                message="暂时没法确认你的身份。重新打开程序再试。",
            )
        session_id = scope.value.removeprefix("session:")
        if not access.is_protected(session_id):
            if guest:
                return _rejection_response(request, code="investigator_guest_missing_session",
                                           message="这个团没有加入码，请找主持人。")
            return None
        if guest and _JOIN_PATH.fullmatch(request.url.path):
            return None
        role = session_role_from_request(request, access, session_id)
        actor_match = _INVESTIGATOR_PATH.match(request.url.path)
        actor_id = unquote(actor_match.group("actor_id")) if actor_match else None
        seen_by_keeper.set(not guest and role == "keeper")
        if (not guest and role == "keeper") or (
            not require_keeper and actor_id is not None and role == actor_id and role != "keeper"
        ):
            return None
        return _rejection_response(
            request,
            code="session_role_required",
            message="这个浏览器还没有入座。请用你在这个团的加入码进入。",
            join_href=table_path(session_id, "join"),
        )

    def _resolve_context_for_safe_request(
        self,
        request: Request,
    ) -> tuple[str, str]:
        cookie = request.cookies.get(self._context_cookie_name(request), "")
        context_id = self._validate_context_cookie(request, cookie)
        if context_id is not None:
            return context_id, cookie
        context_id = secrets.token_urlsafe(24)
        signature = self._sign(
            self._capability_message(request, f"context:{context_id}")
        )
        return context_id, f"{context_id}.{signature}"

    def _has_valid_capability(
        self,
        request: Request,
        scope: LocalTrustScope,
    ) -> bool:
        context_cookie = request.cookies.get(self._context_cookie_name(request), "")
        context_id = self._validate_context_cookie(request, context_cookie)
        if context_id is None:
            return False
        proof_cookie = request.cookies.get(self._proof_cookie_name(request, scope), "")
        expected = self._sign(
            self._capability_message(request, f"proof:{context_id}:{scope.value}")
        )
        return hmac.compare_digest(proof_cookie, expected)

    def _validate_context_cookie(self, request: Request, value: str) -> str | None:
        context_id, separator, signature = value.rpartition(".")
        if not separator or not context_id or not signature:
            return None
        expected = self._sign(self._capability_message(request, f"context:{context_id}"))
        if not hmac.compare_digest(signature, expected):
            return None
        return context_id

    def _set_capability_cookies(
        self,
        response: Response,
        *,
        request: Request,
        context_id: str,
        context_cookie: str,
        scope: LocalTrustScope,
    ) -> None:
        secure = request.url.scheme == "https"
        cookie_options = {
            "max_age": LOCAL_CAPABILITY_MAX_AGE_SECONDS,
            "httponly": True,
            "secure": secure,
            "samesite": "strict",
            "path": "/",
        }
        response.set_cookie(
            self._context_cookie_name(request),
            context_cookie,
            **cookie_options,
        )
        for proof_scope in {LocalTrustScope("general"), scope}:
            response.set_cookie(
                self._proof_cookie_name(request, proof_scope),
                self._sign(self._capability_message(
                    request, f"proof:{context_id}:{proof_scope.value}",
                )),
                **cookie_options,
            )
        response.headers["Cache-Control"] = "no-store"
        response.headers["Vary"] = "Cookie"

    def _context_cookie_name(self, request: Request) -> str:
        return local_context_cookie_name(
            origin=request.state.local_cookie_origin, namespace=self._cookie_namespace,
        )

    def _proof_cookie_name(self, request: Request, scope: LocalTrustScope) -> str:
        return local_trust_proof_cookie_name(
            scope, origin=request.state.local_cookie_origin,
            namespace=self._cookie_namespace,
        )

    def _capability_message(self, request: Request, value: str) -> str:
        return f"v2:{self._cookie_namespace or ''}:{request.state.local_cookie_origin}:{value}"

    def _migrate_role_cookies(self, request: Request, response: Response) -> None:
        if request.method.upper() not in _SAFE_METHODS or response.status_code >= 400:
            return
        access = getattr(request.app.state, "session_role_access", None)
        if access is None:
            return
        migrations = getattr(request.state, "local_role_cookie_migrations", {})
        for session_id, value in migrations.items():
            role, _, code = value.rpartition(".")
            # Never replace a response with a credential revoked while it was being rendered.
            if access.verify_code(session_id, role, code):
                set_session_role_cookie(
                    response, access=access, request=request, session_id=session_id,
                    role=role, secure=request.url.scheme == "https", issued_code=code,
                )

    def _sign(self, value: str) -> str:
        return hmac.new(
            self._signing_secret,
            value.encode("utf-8"),
            hashlib.sha256,
        ).hexdigest()


def _request_host(request: Request) -> str | None:
    raw_host = request.headers.get("host", "")
    try:
        parsed = urlsplit(f"//{raw_host}")
        if parsed.username is not None or parsed.password is not None:
            return None
        _ = parsed.port
        return parsed.hostname.lower() if parsed.hostname else None
    except ValueError:
        return None


def _is_in_process_test_request(request: Request, host: str | None) -> bool:
    extensions = request.scope.get("extensions") or {}
    return bool(
        host == "testserver"
        and request.client is not None
        and request.client.host == "testclient"
        and "http.response.debug" in extensions
    )


def _same_origin_error(request: Request, request_host: str) -> str | None:
    origin = request.headers.get("origin")
    referer = request.headers.get("referer")
    candidate = origin or referer
    if not candidate:
        return "没有执行。请从启动器重新打开页面再试。"
    if candidate == "null":
        return "这个请求不是从本程序的页面发来的，没有执行。"
    try:
        parsed = urlsplit(candidate)
        request_port = request.url.port or _default_port(request.url.scheme)
        candidate_port = parsed.port or _default_port(parsed.scheme)
    except ValueError:
        return "这个请求不是从本程序的页面发来的，没有执行。"
    if (
        parsed.scheme != request.url.scheme
        or parsed.hostname is None
        or parsed.hostname.lower() != request_host
        or candidate_port != request_port
    ):
        return "这个请求不是从本程序的页面发来的，没有执行。"
    return None


def _default_port(scheme: str) -> int | None:
    if scheme == "http":
        return 80
    if scheme == "https":
        return 443
    return None


def _rejection_response(
    request: Request,
    *,
    code: str,
    message: str,
    join_href: str | None = None,
) -> Response:
    headers = {"Cache-Control": "no-store", "Referrer-Policy": "no-referrer", "X-CoC-Reason": code}
    if _prefers_html(request):
        links = [("用加入码进入", join_href)] if join_href else []
        if not getattr(request.state, "investigator_guest", False):
            links.append(("← 回到我的团", "/app/sessions"))
        page = render_message_page(message, status_code=403, links=links)
        page.headers.update(headers)
        return page
    return JSONResponse(
        {
            "detail": {
                "code": code,
                "message": message,
                "scope": "local_web_trust_boundary",
            }
        },
        status_code=403,
        headers=headers,
    )


def _prefers_html(request: Request) -> bool:
    if request.url.path == "/" or request.url.path.startswith("/app"):
        return True
    return "text/html" in request.headers.get("accept", "").lower()
