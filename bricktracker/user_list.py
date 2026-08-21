from typing import Self

from .record_list import BrickRecordList
from .sql import BrickSQL
from .user import BrickUser


# All household member accounts
class BrickUserList(BrickRecordList[BrickUser]):
    select_query: str = 'user/list'

    # All users
    def all(self, /) -> Self:
        for record in self.select():
            user = BrickUser()
            user.ingest(record)
            self.records.append(user)

        return self

    # Every user with a Rebrickable account connected - used by the
    # cron-triggered "sync all users" task, which has no single logged-in
    # user to scope to.
    def with_rebrickable_token(self, /) -> Self:
        for record in self.select(
            override_query='user/list_with_rebrickable_token',
        ):
            user = BrickUser()
            user.ingest(record)
            self.records.append(user)

        return self

    # How many accounts exist - used on every request (before_request) to
    # decide whether to show the first-run setup wizard instead of the
    # normal login page. failsafe=True + a broad catch: on a database that
    # still needs the migration adding bricktracker_users (or doesn't exist
    # yet at all), this must return 0 rather than raise - the setup wizard
    # itself runs the pending upgrade before creating the first account.
    @staticmethod
    def count() -> int:
        try:
            result = BrickSQL(failsafe=True).fetchone('user/count')
        except Exception:
            return 0

        return result['count'] if result else 0

    # How many admin accounts exist - used to block deleting the last one
    @staticmethod
    def count_admins() -> int:
        result = BrickSQL().fetchone('user/count_admins')

        return result['count'] if result else 0
