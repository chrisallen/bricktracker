import uuid
from datetime import date, datetime

from sqlalchemy import Boolean, DateTime, ForeignKey, Integer, Numeric, String, Text, func
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from ..database import Base


class OwnedSet(Base):
    __tablename__ = 'owned_sets'

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    set_num: Mapped[str] = mapped_column(String, ForeignKey('catalog_sets.set_num'), nullable=False)
    build_status: Mapped[str] = mapped_column(String, nullable=False, default='built')
    acquired_date: Mapped[date | None] = mapped_column(nullable=True)
    purchase_price: Mapped[float | None] = mapped_column(Numeric(10, 2), nullable=True)
    purchase_location_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey('purchase_locations.id'), nullable=True,
    )
    storage_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey('storages.id'), nullable=True)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class OwnedSetPerson(Base):
    __tablename__ = 'owned_set_people'

    owned_set_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey('owned_sets.id'), primary_key=True)
    person_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey('people.id'), primary_key=True)


class OwnedSetTag(Base):
    __tablename__ = 'owned_set_tags'

    owned_set_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey('owned_sets.id'), primary_key=True)
    tag_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey('tags.id'), primary_key=True)


class OwnedSetStatus(Base):
    __tablename__ = 'owned_set_statuses'

    owned_set_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey('owned_sets.id'), primary_key=True)
    status_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey('statuses.id'), primary_key=True)


class OwnedSetPartStatus(Base):
    __tablename__ = 'owned_set_part_status'

    owned_set_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey('owned_sets.id'), primary_key=True)
    part_num: Mapped[str] = mapped_column(String, ForeignKey('catalog_parts.part_num'), primary_key=True)
    color_id: Mapped[int] = mapped_column(Integer, ForeignKey('catalog_colors.color_id'), primary_key=True)
    is_spare: Mapped[bool] = mapped_column(Boolean, primary_key=True, default=False)
    quantity_missing: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    quantity_damaged: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    checked: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
