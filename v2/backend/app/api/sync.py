from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from .. import brickset
from ..auth import get_current_user
from ..config import settings
from ..database import get_db
from ..models import SyncAccount, User
from ..schemas.sync import BricksetConnectRequest, SyncAccountOut

router = APIRouter(prefix='/sync/brickset', tags=['sync'])


def _get_account(db: Session, user: User) -> SyncAccount | None:
    return db.scalar(
        select(SyncAccount).where(SyncAccount.user_id == user.id, SyncAccount.provider == 'brickset'),
    )


@router.get('', response_model=SyncAccountOut | None)
def get_status(user: User = Depends(get_current_user), db: Session = Depends(get_db)) -> SyncAccount | None:
    return _get_account(db, user)


@router.post('/connect', response_model=SyncAccountOut)
def connect(
    payload: BricksetConnectRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> SyncAccount:
    if not settings.brickset_api_key:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail='Brickset API key not configured',
        )

    try:
        user_hash = brickset.login(settings.brickset_api_key, payload.username, payload.password)
    except brickset.BricksetError as error:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=error.message) from error

    account = _get_account(db, user)
    if account is None:
        account = SyncAccount(user_id=user.id, provider='brickset')
        db.add(account)

    account.external_username = payload.username
    account.credential = user_hash
    db.commit()
    db.refresh(account)

    return account


@router.delete('', status_code=status.HTTP_204_NO_CONTENT)
def disconnect(user: User = Depends(get_current_user), db: Session = Depends(get_db)) -> None:
    account = _get_account(db, user)
    if account is not None:
        db.delete(account)
        db.commit()
