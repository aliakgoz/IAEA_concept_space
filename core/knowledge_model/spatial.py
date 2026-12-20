"""Versioned visual maps and their concept coordinates."""

from typing import Annotated
from uuid import UUID

from pydantic import Field

from core.knowledge_model.records import IdentifiedRecord, Label, RecordKey, Version, record_id

_Coordinate = Annotated[float, Field(allow_inf_nan=False)]


class SpatialMap(IdentifiedRecord):
    key: RecordKey
    version: Version
    semantic_space: Label
    projection_method: Label
    projection_version: Label

    @property
    def id(self) -> UUID:
        return record_id("spatial-map", self.key, self.version)


class SpatialRepresentation(IdentifiedRecord):
    map_id: UUID
    concept_id: UUID
    position: tuple[_Coordinate, _Coordinate, _Coordinate]

    @property
    def id(self) -> UUID:
        return record_id("spatial-position", str(self.map_id), str(self.concept_id))
