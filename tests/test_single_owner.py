from unittest.mock import MagicMock,patch
import pytest
from fastapi import HTTPException
from starlette.requests import Request
from fastapi.testclient import TestClient
from app.services import ownership as o
from app.api import deps
from app.main import app

OWNER={"id":"owner","email":"owner@example.com","google_subject_id":"subject","is_active":True}


def owner_db(active=True):
    db=MagicMock();reg=MagicMock();u=MagicMock()
    reg.select.return_value.eq.return_value.maybe_single.return_value.execute.return_value.data={"user_id":"owner"}
    u.select.return_value.eq.return_value.maybe_single.return_value.execute.return_value.data={**OWNER,"is_active":active}
    db.table.side_effect=lambda name:reg if name=="personal_owner" else u
    return db


def test_owner_must_be_registered_and_active():
    assert o.is_owner(owner_db(),"owner")
    assert not o.is_owner(owner_db(),"other")
    assert not o.is_owner(owner_db(False),"owner")
    db=MagicMock();db.table.side_effect=RuntimeError("offline")
    assert not o.is_owner(db,"owner")


@pytest.mark.parametrize("change",[{"id":"other"},{"verified_email":False},{"email":"other@example.com"}])
def test_google_identity_requires_verified_email_and_pinned_subject(change):
    identity={"id":"subject","email":"owner@example.com","verified_email":True,**change}
    assert not o.admits_google_identity(owner_db(),identity)


def test_designated_google_identity_is_admitted():
    assert o.admits_google_identity(owner_db(),{"id":"subject","email":"owner@example.com","verified_email":True})


@pytest.mark.asyncio
async def test_old_nonowner_session_is_rejected():
    db=MagicMock()
    db.table.return_value.select.return_value.or_.return_value.gt.return_value.maybe_single.return_value.execute.return_value.data={"users":{"id":"other"}}
    req=Request({"type":"http","headers":[(b"cookie",b"health_session=test")]})
    with patch.object(deps,"get_db",return_value=db),patch.object(o,"is_owner",return_value=False):
        with pytest.raises(HTTPException) as exc:
            await deps.get_current_user(req)
    assert exc.value.status_code==401


def test_oauth_rejects_nonowner_before_any_write():
    class Resp:
        status_code=200
        def __init__(self,data):self.data=data
        def json(self):return self.data
    class Client:
        async def __aenter__(self):return self
        async def __aexit__(self,*a):pass
        async def post(self,*a,**k):return Resp({"access_token":"test"})
        async def get(self,*a,**k):return Resp({"id":"other","email":"other@example.com","verified_email":True})
    db=owner_db()
    with patch("app.api.routers.auth.httpx.AsyncClient",return_value=Client()),patch("app.api.routers.auth.get_db",return_value=db):
        client=TestClient(app)
        client.cookies.set("oauth_state","test")
        r=client.get("/api/auth/google/callback?code=test&state=test",follow_redirects=False)
    assert "owner_access_required" in r.headers["location"]
    for call in db.mock_calls:
        assert not any(op in str(call) for op in [".update(",".insert(",".upsert("])
