"""Reference taxonomy of unclaimed/dormant/abandoned asset categories.

Pure reference data: a lookup table the Architect's piles tag against, plus
an honest flag for whether each category has a real, queryable public
source or not. Nothing here sources, fetches, or auto-claims anything.
"""
import enum

from sqlalchemy import Column, Enum, String, Text

from app.core.database import Base


class Queryability(str, enum.Enum):
    DIRECT_QUERYABLE = "DIRECT_QUERYABLE"        # a real public database/lookup exists today
    FRAGMENTED_MANUAL = "FRAGMENTED_MANUAL"       # real category, but county/agency-by-agency, no central lookup
    NO_DATABASE = "NO_DATABASE"                   # no searchable claims database exists for this category


class AssetCategory(Base):
    __tablename__ = "asset_categories"
    category_code = Column(String, primary_key=True)
    category_name = Column(String, nullable=False)
    description = Column(Text, nullable=False)
    queryability = Column(Enum(Queryability), nullable=False, index=True)
    example_sources = Column(Text, nullable=True)  # real named sources/registries, comma separated
    notes = Column(Text, nullable=True)
