from datetime import timedelta


class RetryPolicy:
    """Exponential backoff with full jitter.

    Full jitter spreads out retries of deliveries that failed together, so they
    do not all hit the channel again at the same moment.
    """

    def __init__(self, *, max_attempts: int, base_delay: timedelta, max_delay: timedelta) -> None:
        self._max_attempts: int = max_attempts
        self._base_delay: timedelta = base_delay
        self._max_delay: timedelta = max_delay

    def delay(self, attempt: int, jitter: float) -> timedelta | None:
        """Wait before the next attempt, or None once attempts are spent.

        Args:
            attempt: Attempts made so far, the failed one included.
            jitter: A number in [0, 1) supplied by the caller.
        """
        if attempt >= self._max_attempts:
            return None
        bound: timedelta = min(self._max_delay, self._base_delay * (2 ** (attempt - 1)))
        return bound * jitter
