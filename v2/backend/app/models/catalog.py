from sqlalchemy import Boolean, ForeignKey, ForeignKeyConstraint, Integer, String
from sqlalchemy.orm import Mapped, mapped_column

from ..database import Base


class CatalogSet(Base):
    __tablename__ = 'catalog_sets'

    set_num: Mapped[str] = mapped_column(String, primary_key=True)
    name: Mapped[str] = mapped_column(String, nullable=False)
    year: Mapped[int | None] = mapped_column(Integer, nullable=True)
    theme_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    num_parts: Mapped[int | None] = mapped_column(Integer, nullable=True)
    image_url: Mapped[str | None] = mapped_column(String, nullable=True)


class CatalogColor(Base):
    __tablename__ = 'catalog_colors'

    color_id: Mapped[int] = mapped_column(Integer, primary_key=True)
    name: Mapped[str] = mapped_column(String, nullable=False)
    rgb: Mapped[str | None] = mapped_column(String, nullable=True)
    is_trans: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)


class CatalogPart(Base):
    __tablename__ = 'catalog_parts'

    part_num: Mapped[str] = mapped_column(String, primary_key=True)
    name: Mapped[str] = mapped_column(String, nullable=False)
    part_cat_id: Mapped[int | None] = mapped_column(Integer, nullable=True)


class CatalogSetInventory(Base):
    __tablename__ = 'catalog_set_inventory'
    __table_args__ = (
        ForeignKeyConstraint(['color_id'], ['catalog_colors.color_id']),
    )

    set_num: Mapped[str] = mapped_column(String, ForeignKey('catalog_sets.set_num'), primary_key=True)
    part_num: Mapped[str] = mapped_column(String, ForeignKey('catalog_parts.part_num'), primary_key=True)
    color_id: Mapped[int] = mapped_column(Integer, primary_key=True)
    quantity: Mapped[int] = mapped_column(Integer, nullable=False)
    is_spare: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, primary_key=True)
