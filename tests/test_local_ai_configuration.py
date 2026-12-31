from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import re
from threading import Event
from typing import Any

import httpx
import pytest
from fastapi.testclient import TestClient

from coc_runner.application.local_ai_configuration import InstalledModel, LocalAIConfiguration, read_installed_models
from coc_runner.application.keeper_turn_draft import KeeperTurnDraftRequest
from coc_runner.config import Settings
from coc_runner.domain.errors import ConflictError
from coc_runner.main import create_app
from tests.helpers import all_sessions
from tests.test_keeper_local_turn_draft import setup, _snapshot
from tests.test_web_session_role_access import _network_client, LOCAL_ORIGIN


PATH = '/app/local-ai'
FIELDS = {'revision':'0','operation':'enable','provider':'ollama',
          'base_url':'http://127.0.0.1:11549','model':'qwen2.5:1.5b'}


@pytest.mark.parametrize('url', ['https://outside.invalid', 'http://127.0.0.1@outside.invalid',
    'http://name:SECRET@127.0.0.1', 'file:///private', 'http://127.0.0.1/api/generate',
    'http://127.0.0.1?secret=SECRET', 'http://127.0.0.1/#SECRET', 'http://127.0.0.1:99999'])
def test_unsafe_configuration_is_rejected_without_network(client: TestClient, monkeypatch: pytest.MonkeyPatch, url: str) -> None:
    def denied(*_args: Any, **_kwargs: Any) -> None:
        raise AssertionError('No transport permitted')
    monkeypatch.setattr(httpx.Client, 'stream', denied)
    for operation in ['enable','inspect']:
        result=client.post(PATH, data=FIELDS | {'operation':operation,'base_url':url})
        assert result.status_code==400 and 'SECRET' not in result.text
    assert client.app.state.local_ai_configuration.current().revision==0


@pytest.mark.parametrize('provider', ['ollama','openai_compatible','llamacpp'])
def test_save_and_disable_never_call_provider_or_change_session(client: TestClient, provider: str) -> None:
    sid, _, _, fake, _ = setup(client)
    before=_snapshot(client,sid)
    assert client.get(PATH).status_code==200
    assert fake.calls==[]
    saved=client.post(PATH,data=FIELDS | {'provider':provider},follow_redirects=False)
    assert saved.status_code==303
    llm=client.app.state.local_llm_service
    assert llm.enabled and llm.provider.model=='qwen2.5:1.5b'
    assert llm.provider.base_url=='http://127.0.0.1:11549/v1'
    assert llm.provider.api_key is None and llm.provider.timeout_seconds>=90
    assert _snapshot(client,sid)==before and fake.calls==[]
    assert client.post(PATH,data=FIELDS).status_code==409
    assert client.post(PATH,data={'operation':'disable','revision':'1'},follow_redirects=False).status_code==303
    assert not client.app.state.local_llm_service.enabled
    assert _snapshot(client,sid)==before and fake.calls==[]


def test_preferences_survive_restart_without_session_changes(tmp_path: Path) -> None:
    settings=Settings(db_url=f'sqlite:///{(tmp_path / "campaign.sqlite").as_posix()}')
    with TestClient(create_app(settings)) as first:
        assert first.post(PATH,data=FIELDS,follow_redirects=False).status_code==303
    with TestClient(create_app(settings)) as second:
        assert second.app.state.local_llm_service.enabled
        assert second.app.state.local_llm_service.provider.model=='qwen2.5:1.5b'
        assert all_sessions(second.app.state.session_service)==[]
        assert second.post(PATH,data={'operation':'disable','revision':'1'},follow_redirects=False).status_code==303
    with TestClient(create_app(settings)) as third:
        assert not third.app.state.local_llm_service.enabled
        assert '现在没有用 AI' in third.get(PATH).text


@pytest.mark.parametrize('provider,endpoint,key,namekey',[
    ('ollama','http://127.0.0.1:11549/api/tags','models','name'),
    ('openai_compatible','http://127.0.0.1:11549/v1/models','data','id'),
    ('llamacpp','http://127.0.0.1:11549/v1/models','data','id'),
])
def test_explicit_catalog_is_single_read_only_request(
    client: TestClient, monkeypatch: pytest.MonkeyPatch, provider: str, endpoint: str, key: str, namekey: str,
) -> None:
    calls=[]
    original=httpx.Client
    def handler(request: httpx.Request) -> httpx.Response:
        calls.append(request)
        assert request.method=='GET' and str(request.url)==endpoint
        return httpx.Response(200,json={key:[{namekey:'qwen2.5:1.5b'},{namekey:'<script>secret</script>'},{namekey:'nomic-embed-text:latest'},{namekey:'qwen2.5:1.5b'}]})
    def configured(**kwargs: Any) -> httpx.Client:
        assert kwargs['trust_env'] is False and kwargs['follow_redirects'] is False
        return original(transport=httpx.MockTransport(handler),**kwargs)
    monkeypatch.setattr('coc_runner.application.local_ai_configuration.httpx.Client', configured)
    page=client.post(PATH,data=FIELDS | {'operation':'inspect','provider':provider})
    assert page.status_code==200 and re.findall(r'name="model" value="([^"]*)" aria-pressed', page.text)==['qwen2.5:1.5b']
    assert '<script>secret' not in page.text and 'nomic' not in page.text
    assert len(calls)==1 and client.app.state.local_ai_configuration.current().revision==0
    assert not client.app.state.local_llm_service.enabled


@pytest.mark.parametrize('response', ['missing','invalid','redirect','error','large'])
def test_catalog_failure_does_not_persist_or_retry(monkeypatch: pytest.MonkeyPatch, response: str) -> None:
    calls=[]
    original=httpx.Client
    def handler(request: httpx.Request) -> httpx.Response:
        calls.append(request)
        return {'missing':httpx.Response(200,json={}), 'invalid':httpx.Response(200,text='PRIVATE RAW'),
                'redirect':httpx.Response(302,headers={'location':'https://outside.invalid/PRIVATE'}),
                'error':httpx.Response(500,text='PRIVATE RAW'), 'large':httpx.Response(200,content=b'X'*262145)}[response]
    monkeypatch.setattr('coc_runner.application.local_ai_configuration.httpx.Client',
                        lambda **kwargs: original(transport=httpx.MockTransport(handler),**kwargs))
    with pytest.raises(ValueError) as error:
        read_installed_models(LocalAIConfiguration(base_url=FIELDS['base_url']))
    assert 'PRIVATE' not in str(error.value) and len(calls)==1


def test_role_and_csrf_protect_machine_settings(client: TestClient) -> None:
    sid, _, actors, _, _ = setup(client)
    with _network_client(client.app) as stranger:
        assert stranger.get(PATH).status_code==403
        stranger.get(f'/app/sessions/{sid}/join')
        assert stranger.post(f'/app/sessions/{sid}/join',data={'code':client.app.state.session_role_access.code_for(sid,actors[0])},
                             headers={'origin':LOCAL_ORIGIN},follow_redirects=False).status_code==303
        assert stranger.get(PATH).status_code==403
        assert stranger.post(PATH,data=FIELDS,headers={'origin':LOCAL_ORIGIN}).status_code==403
    with _network_client(client.app) as keeper:
        keeper.get(f'/app/sessions/{sid}/join')
        assert keeper.post(f'/app/sessions/{sid}/join',data={'code':client.app.state.session_role_access.code_for(sid,'keeper')},
                           headers={'origin':LOCAL_ORIGIN},follow_redirects=False).status_code==303
        assert keeper.get(PATH).status_code==200
        assert keeper.post(PATH,data=FIELDS,headers={'origin':'https://outside.invalid'}).status_code==403
        assert keeper.post(PATH,data=FIELDS,headers={'origin':LOCAL_ORIGIN},follow_redirects=False).status_code==303


def test_corrupt_saved_preferences_fall_back_to_manual_without_blocking_start(tmp_path: Path) -> None:
    from sqlalchemy import text
    from coc_runner.infrastructure.database import Database
    settings=Settings(db_url=f'sqlite:///{(tmp_path / "bad-prefs.sqlite").as_posix()}')
    database=Database(settings.db_url)
    database.create_all()
    with database.engine.begin() as db:
        db.execute(text("INSERT INTO local_ai_configuration VALUES ('local-ai', 1, 'PRIVATE INVALID JSON')"))
    database.engine.dispose()
    with TestClient(create_app(settings)) as peer:
        assert not peer.app.state.local_llm_service.enabled
        page=peer.get(PATH)
        assert page.status_code==200 and 'PRIVATE' not in page.text
        assert peer.post(PATH,data=FIELDS | {'revision':'1'},follow_redirects=False).status_code==303


def test_disable_during_generation_discards_late_result(client: TestClient) -> None:
    sid, _, _, fake, fields=setup(client)
    old=client.app.state.local_llm_service
    entered, release=Event(),Event()
    def wait() -> None:
        entered.set()
        assert release.wait(10)
    fake.callback=wait
    before=_snapshot(client,sid)
    request=KeeperTurnDraftRequest.model_validate(fields)
    with ThreadPoolExecutor(max_workers=1) as executor:
        pending=executor.submit(client.app.state.keeper_turn_draft_service.prepare,sid,request,old,
                                still_current=lambda:client.app.state.local_llm_service is old,
                                commit_guard=client.app.state.local_ai_configuration.commit_guard())
        assert entered.wait(5)
        try:
            assert client.post(PATH,data={'operation':'disable','revision':'0'},follow_redirects=False).status_code==303
        finally:
            release.set()
        with pytest.raises(ConflictError):
            pending.result(timeout=5)
    assert len(fake.calls)==1 and _snapshot(client,sid)==before


def test_two_runtimes_synchronize_persisted_preferences_and_reject_stale_save(tmp_path: Path) -> None:
    settings=Settings(db_url=f'sqlite:///{(tmp_path / "shared.sqlite").as_posix()}')
    with TestClient(create_app(settings)) as first, TestClient(create_app(settings)) as second:
        assert first.post(PATH,data=FIELDS,follow_redirects=False).status_code==303
        assert second.get(PATH).status_code==200 and second.app.state.local_llm_service.enabled
        assert second.post(PATH,data=FIELDS).status_code==409
        assert first.post(PATH,data={'operation':'disable','revision':'1'},follow_redirects=False).status_code==303
        assert second.get(PATH).status_code==200 and not second.app.state.local_llm_service.enabled


def test_explicit_model_is_not_silently_replaced_with_runtime_default(client: TestClient) -> None:
    assert client.post(PATH,data=FIELDS | {'model':'qwen3-coder-next:local'},follow_redirects=False).status_code==303
    assert client.app.state.local_llm_service.provider.model=='qwen3-coder-next:local'


def test_missing_model_or_unknown_choice_never_saves_preferences(client: TestClient) -> None:
    for change in [{'operation':'approve'}, {'model':''}, {'revision':'-1'}, {'provider':'external'}]:
        assert client.post(PATH,data=FIELDS | change).status_code==400
    assert client.app.state.local_ai_configuration.current().revision==0


def test_disabled_old_service_reference_cannot_issue_followup_calls(client: TestClient) -> None:
    from coc_runner.application.local_llm_service import LocalLLMAssistantRequest
    _, _, _, fake, _ = setup(client)
    old=client.app.state.local_llm_service
    assert client.post(PATH,data={'operation':'disable','revision':'0'},follow_redirects=False).status_code==303
    result=old.generate_assistant(LocalLLMAssistantRequest(
        workspace_key='keeper_player_turn_draft',task_key='test',task_label='不得再请求',context={},
    ))
    assert result.status=='disabled' and fake.calls==[]


def test_the_ai_players_can_have_a_model_of_their_own(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr('coc_runner.api.routes.local_ai_configuration.read_installed_models',
                        lambda configuration: [InstalledModel('qwen2.5:1.5b', '1.0 GB'), InstalledModel('small:4b', '3.3 GB')])
    assert client.post(PATH,data={'operation':'players','revision':'0','player_model':'small:4b'}).status_code==400, 'nothing is switched on yet'
    client.post(PATH,data=FIELDS)
    page=client.post(PATH,data=FIELDS | {'operation':'inspect','revision':'1'})
    assert '<select name="player_model">' in page.text
    client.post(PATH,data={'operation':'players','revision':'1','player_model':'small:4b'})
    llm=client.app.state.local_llm_service
    assert (llm.provider.model, llm.for_players().provider.model)==('qwen2.5:1.5b','small:4b')
    assert 'AI 玩家用的是 small:4b' in client.get(PATH).text
    client.post(PATH,data=FIELDS | {'revision':'2','model':'other:9b'})
    assert client.app.state.local_llm_service.for_players().provider.model=='small:4b', 'another Keeper does not send the players away'
    client.post(PATH,data={'operation':'players','revision':'3','player_model':''})
    llm=client.app.state.local_llm_service
    assert llm.for_players() is llm and 'AI 玩家用的是' not in client.get(PATH).text
