from typing import Any, Self

from .metadata_list import BrickMetadataList
from .wish_owner import BrickWishOwner


# Lego sets owner list
class BrickWishOwnerList(BrickMetadataList[BrickWishOwner]):
    kind: str = 'wish owners'

    # Database
    table: str = 'bricktracker_wish_owners'
    order: str = '"bricktracker_metadata_owners"."name"'

    # Queries
    select_query = 'set/metadata/owner/list'

    # Instantiate the list with the proper class
    @classmethod
    def new(cls, /, *, force: bool = False) -> Self:
        return cls(BrickWishOwner, force=force)

    # Which owner ids are assigned to a record - the record must already
    # have been selected with owners=BrickWishOwnerList.as_columns() joined
    # in, otherwise none of these columns exist on it and this returns [].
    @classmethod
    def assigned_to(cls, record: Any, /) -> list[str]:
        return [
            owner.fields.id
            for owner in cls.list()
            if getattr(record.fields, owner.as_column(), 0) == 1
        ]
