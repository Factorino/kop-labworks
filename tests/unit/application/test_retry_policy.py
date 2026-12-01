# --- UNIT: Retry policy timing and limits -----------------------------------

from datetime import timedelta

import pytest

from kop.application.services.retry_policy import RetryPolicy


# UNIT-87
@pytest.mark.parametrize(
    ("attempt", "jitter", "seconds"),
    [(1, 0.5, 5), (2, 0.5, 10), (3, 0.5, 15), (4, 0.0, 0), (5, 0.5, None)],
    ids=(
        "first-attempt",
        "exponential-backoff",
        "delay-capped",
        "zero-jitter",
        "attempts-exhausted",
    ),
)
def test_retry_delay_respects_backoff_cap_jitter_and_attempt_limit(
    attempt: int,
    jitter: float,
    seconds: int | None,
) -> None:
    policy: RetryPolicy = RetryPolicy(
        max_attempts=5,
        base_delay=timedelta(seconds=10),
        max_delay=timedelta(seconds=30),
    )

    assert policy.delay(attempt, jitter) == (
        None if seconds is None else timedelta(seconds=seconds)
    )
