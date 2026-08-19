from typing import Self
from uuid import uuid4

from flask_login import UserMixin
from werkzeug.security import check_password_hash, generate_password_hash

from .exceptions import NotFoundException
from .record import BrickRecord
from .sql import BrickSQL


# A logged-in household member
class BrickUser(BrickRecord, UserMixin):
    select_query: str = 'user/select'
    insert_query: str = 'user/insert'

    # Flask-Login identifies a user by get_id() - fields.id lives under
    # BrickRecordFields, not as a plain attribute, so the UserMixin default
    # (which reads self.id) doesn't apply here.
    def get_id(self, /) -> str:
        return str(self.fields.id)

    # Set a new password (always hashed, never stored/compared in plaintext)
    def set_password(self, password: str, /) -> None:
        self.fields.password_hash = generate_password_hash(password)

    # Check a submitted password against the stored hash
    def check_password(self, password: str, /) -> bool:
        return check_password_hash(self.fields.password_hash, password)

    # Insert a new user, generating its id and defaulting optional fields
    def insert(self, /, **context) -> None:
        self.fields.id = str(uuid4())

        if not hasattr(self.fields, 'is_admin'):
            self.fields.is_admin = False

        if not hasattr(self.fields, 'owner_id'):
            self.fields.owner_id = None

        if not hasattr(self.fields, 'must_change_password'):
            self.fields.must_change_password = False

        super().insert(**context)

    # Select a specific user (by id)
    def select_specific(self, id: str, /) -> Self:
        self.fields.id = id

        if not self.select():
            raise NotFoundException(
                'User with ID {id} was not found in the database'.format(
                    id=id,
                ),
            )

        return self

    # Select a specific user (by username)
    def select_by_username(self, username: str, /) -> Self:
        self.fields.username = username

        if not self.select(override_query='user/select_by_username'):
            raise NotFoundException(
                'User {username} was not found in the database'.format(
                    username=username,
                ),
            )

        return self

    # Delete from database
    def delete(self, /) -> None:
        BrickSQL().execute_and_commit(
            'user/delete',
            parameters={'id': self.fields.id},
        )

    # Update a single field (not password - that goes through set_password())
    def update_field(self, field: str, /, *, value) -> None:
        BrickSQL().execute_and_commit(
            'user/update/field',
            parameters={'id': self.fields.id, 'value': value},
            field=field,
        )

        setattr(self.fields, field, value)
