"""Checking that a time is free and taking it must not mix with the same in another request."""
import functools
import threading

# The whole app is one process, so a lock in it is enough. Reentrant, because a request
# that holds it may also create the occurrences of recurring tasks
schedule_lock = threading.RLock()


def one_at_a_time(endpoint):
    """For endpoints that put tasks into the calendar."""

    @functools.wraps(endpoint)
    def run(*args, **kwargs):
        with schedule_lock:
            return endpoint(*args, **kwargs)

    return run
