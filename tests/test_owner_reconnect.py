from unittest.mock import MagicMock, patch
from fastapi.testclient import TestClient
from app.main import app
from app.services.encryption import encrypt, decrypt
import pytest

@pytest.mark.parametrize("sends_refresh",[True,False])
def test_owner_reconnect_preserves_refresh_and_enqueues_sync(sends_refresh):
    old=encrypt("old-refresh")
    tokens={"access_token":"test-access","expires_in":3600}
    if sends_refresh:tokens["refresh_token"]="new-refresh"
    class Resp:
        status_code=200
        def __init__(self,d):self.d=d
        def json(self):return self.d
    class Provider:
        async def __aenter__(self):return self
        async def __aexit__(self,*a):pass
        async def post(self,*a,**k):return Resp(tokens)
        async def get(self,*a,**k):return Resp({"id":"subject","email":"owner@example.com","verified_email":True})
    db=MagicMock(); tables={n:MagicMock() for n in ['users','oauth_connections','app_sessions']}
    db.table.side_effect=lambda name:tables[name]
    tables['users'].update.return_value.eq.return_value.execute.return_value.data=[{"id":"owner"}]
    tables['oauth_connections'].select.return_value.eq.return_value.eq.return_value.maybe_single.return_value.execute.return_value.data={"id":"c","refresh_token_encrypted":old}
    with patch('app.api.routers.auth.httpx.AsyncClient',return_value=Provider()),patch('app.api.routers.auth.get_db',return_value=db),patch('app.services.ownership.admits_google_identity',return_value=True),patch('app.services.job_queue.enqueue') as enqueue:
        client=TestClient(app);client.cookies.set('oauth_state','state');client.cookies.set('oauth_code_verifier','v')
        r=client.get('/api/auth/google/callback?code=c&state=state',follow_redirects=False)
    assert r.status_code==307 and 'error=' not in r.headers['location']
    stored=tables['oauth_connections'].upsert.call_args.args[0]['refresh_token_encrypted']
    assert decrypt(stored)==('new-refresh' if sends_refresh else 'old-refresh')
    enqueue.assert_called_once()
    assert enqueue.call_args.kwargs['job_type']=='incremental_sync'
    assert 'health_session=' in str(r.headers)
    tables['users'].upsert.assert_not_called()
