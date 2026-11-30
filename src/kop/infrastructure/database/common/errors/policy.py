from __future__ import annotations

from typing import TYPE_CHECKING, Final

from kop.application.errors.channel import ChannelAlreadyExistsError
from kop.application.errors.common import AlreadyExistsError, ConflictError, NotFoundError
from kop.application.errors.post import SlugAlreadyExistsError
from kop.application.errors.user import UsernameAlreadyExistsError
from kop.domain.errors.common import ValidationError
from kop.infrastructure.database.common.errors.handler import DatabaseUnavailableError
from kop.infrastructure.database.common.errors.violations import (
    RETRYABLE,
    ErrorPolicy,
    Kind,
    V,
    entities_from,
    rule,
)
from kop.infrastructure.database.models import BaseORM


if TYPE_CHECKING:
    from kop.infrastructure.database.common.errors.violations import Violation


def build_policy() -> ErrorPolicy:
    return ErrorPolicy(
        metadata=BaseORM.metadata,
        entities=entities_from(BaseORM),
        rules=[
            rule(
                constraint="uq_users_username",
                to=UsernameAlreadyExistsError,
                username=V.values["username"].or_("(unknown)"),
            ),
            rule(
                constraint="uq_posts_slug_live",
                to=SlugAlreadyExistsError,
                slug=V.values["slug"].or_("(unknown)"),
            ),
            rule(
                constraint="uq_channels_type",
                where=lambda violation: {"type", "destination"} <= violation.values.keys(),
                to=ChannelAlreadyExistsError,
                type=V.values["type"],
                destination=V.values["destination"],
            ),
            rule(kind=(Kind.UNIQUE, Kind.PRIMARY_KEY), to=_already_exists),
            rule(
                kind=Kind.FOREIGN_KEY,
                where=lambda violation: violation.referred_entity is not None,
                to=NotFoundError,
                entity=V.referred_entity,
                field=V.referred_column.or_("id"),
                value=V.value.or_("unknown"),
            ),
            rule(
                kind=Kind.FOREIGN_KEY,
                to=ConflictError,
                entity=V.entity.or_("Record"),
                reason="refers to a record that does not exist",
            ),
            rule(
                kind=Kind.FOREIGN_KEY_CHILD,
                to=ConflictError,
                entity=lambda violation: violation.referred_entity or violation.entity or "Record",
                reason="is still referenced by other records",
            ),
            rule(
                kind=Kind.NOT_NULL,
                to=ValidationError,
                subject=V.column.or_("record"),
                reason="must not be null",
            ),
            rule(
                kind=Kind.CHECK,
                to=ValidationError,
                subject=V.column.or_("record"),
                reason="violates a database constraint",
            ),
            rule(
                kind=Kind.VALUE_TOO_LONG,
                to=ValidationError,
                subject=V.column.or_("value"),
                reason="is too long",
            ),
            rule(
                kind=Kind.INVALID_VALUE,
                to=ValidationError,
                subject=V.column.or_("value"),
                reason="has the wrong type",
            ),
            rule(kind=tuple(RETRYABLE), to=DatabaseUnavailableError),
        ],
        default=ConflictError,
        default_bindings={
            "entity": V.entity.or_("Record"),
            "reason": "could not be stored",
        },
    )


def _already_exists(violation: Violation) -> AlreadyExistsError:
    # This error accepts extra criteria through its custom initializer.
    return AlreadyExistsError(entity=violation.entity or "Record", fields=violation.columns)


POLICY: Final[ErrorPolicy] = build_policy()
