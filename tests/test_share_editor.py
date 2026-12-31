from types import SimpleNamespace
from unittest.mock import AsyncMock
from uuid import uuid4

import pytest
from fastapi import HTTPException

from app.api.v1 import drive


@pytest.mark.asyncio
async def test_editor_preserves_unspecified_expiry_and_password(monkeypatch):
    share = SimpleNamespace(allow_download=False, permission="VIEW_ONLY",
                            expires_at="existing", password_hash="existing")
    monkeypatch.setattr(drive, "_owned_share_for_update", AsyncMock(return_value=share))
    db = SimpleNamespace(commit=AsyncMock())
    await drive.update_share_settings(uuid4(), drive.UpdateSharePayload(allow_download=True), db, SimpleNamespace())
    assert share.allow_download and share.permission == "VIEW_AND_DOWNLOAD"
    assert share.expires_at == "existing" and share.password_hash == "existing"
    db.commit.assert_awaited_once()


@pytest.mark.asyncio
async def test_editor_can_clear_expiry_and_password(monkeypatch):
    share = SimpleNamespace(expires_at="existing", password_hash="existing")
    monkeypatch.setattr(drive, "_owned_share_for_update", AsyncMock(return_value=share))
    db = SimpleNamespace(commit=AsyncMock())
    payload = drive.UpdateSharePayload(expires_days=None, password_action="remove")
    await drive.update_share_settings(uuid4(), payload, db, SimpleNamespace())
    assert share.expires_at is None and share.password_hash is None


@pytest.mark.asyncio
async def test_password_set_requires_value():
    with pytest.raises(HTTPException) as error:
        await drive.update_share_settings(uuid4(), drive.UpdateSharePayload(password_action="set"), None, None)
    assert error.value.status_code == 422


@pytest.mark.asyncio
async def test_rotate_changes_token_and_rejects_expired(monkeypatch):
    share = SimpleNamespace(token="old", is_active=True)
    monkeypatch.setattr(drive, "_owned_share_for_update", AsyncMock(return_value=share))
    db = SimpleNamespace(commit=AsyncMock())
    result = await drive.rotate_share_link(uuid4(), db, SimpleNamespace())
    assert share.token != "old" and result["share_url"].endswith(share.token)
    share.is_active = False
    with pytest.raises(HTTPException) as error:
        await drive.rotate_share_link(uuid4(), db, SimpleNamespace())
    assert error.value.status_code == 409


@pytest.mark.asyncio
async def test_editor_scopes_lookup_to_current_owner():
    result = SimpleNamespace(scalar_one_or_none=lambda: None)
    db = SimpleNamespace(execute=AsyncMock(return_value=result))
    with pytest.raises(HTTPException) as error:
        await drive._owned_share_for_update(db, uuid4(), SimpleNamespace(id=uuid4()))
    assert error.value.status_code == 404
    sql = str(db.execute.await_args.args[0])
    assert "shares.owner_id" in sql and "FOR UPDATE" in sql
