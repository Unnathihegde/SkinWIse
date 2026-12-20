"""Account deletion and cleanup hooks."""

from __future__ import annotations

import uuid
from pathlib import Path

from sqlalchemy.orm import Session

from backend.app.models.user import User
from backend.app.services import image_storage


def cleanup_user_uploads(user_id: uuid.UUID, upload_dir: str) -> None:
    """Delete private uploaded files belonging to a user."""

    image_storage.delete_user_upload_dir(Path(upload_dir), user_id)


def delete_account(db: Session, user: User, upload_dir: str) -> None:
    """Delete the user row and private uploads; DB cascades remove related rows."""

    user_id = user.id
    db.delete(user)
    db.commit()
    # Files are removed after the DB commit.
    cleanup_user_uploads(user_id, upload_dir)
