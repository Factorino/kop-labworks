# --- UNIT: Entity identity and equality -------------------------------------

from typing import Final
from uuid import UUID

import pytest

from kop.domain.entities.base import Entity, entity


_ITEM_ID: Final[UUID] = UUID(int=1)
_OTHER_ID: Final[UUID] = UUID(int=2)
_TITLE: Final[str] = "First title"
_NEW_TITLE: Final[str] = "New title"
_UNIQUE_ENTITY_COUNT: Final[int] = 1
_ABSTRACT_ENTITY_ERROR: Final[str] = "cannot be instantiated directly"
_ID_CHANGE_ERROR: Final[str] = "not permitted"


@entity
class Item(Entity[UUID]):
    title: str


@entity
class Other(Entity[UUID]):
    title: str


# UNIT-26
def test_base_entity_cannot_be_instantiated() -> None:
    with pytest.raises(TypeError, match=_ABSTRACT_ENTITY_ERROR):
        Entity(id=_ITEM_ID)


# UNIT-27
def test_entities_are_equal_by_type_and_id() -> None:
    item: Item = Item(id=_ITEM_ID, title=_TITLE)

    assert item == Item(id=_ITEM_ID, title=_NEW_TITLE)
    assert item != Item(id=_OTHER_ID, title=_TITLE)
    assert item != Other(id=_ITEM_ID, title=_TITLE)
    assert item != _ITEM_ID


# UNIT-28
def test_hash_follows_equality() -> None:
    items: set[Item] = {Item(id=_ITEM_ID, title=_TITLE), Item(id=_ITEM_ID, title=_NEW_TITLE)}

    assert len(items) == _UNIQUE_ENTITY_COUNT


# UNIT-29
def test_id_cannot_be_changed() -> None:
    item: Item = Item(id=_ITEM_ID, title=_TITLE)

    with pytest.raises(AttributeError, match=_ID_CHANGE_ERROR):
        item.id = _OTHER_ID


# UNIT-30
def test_other_fields_can_be_changed() -> None:
    item: Item = Item(id=_ITEM_ID, title=_TITLE)

    item.title = _NEW_TITLE

    assert item.title == _NEW_TITLE
