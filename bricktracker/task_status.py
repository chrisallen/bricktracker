import threading
from datetime import datetime, timezone
from typing import Any, Optional

_lock = threading.Lock()
_status: dict[str, dict[str, Any]] = {}


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _empty() -> dict[str, Any]:
    return {
        'running': False,
        'started_at': None,
        'finished_at': None,
        'last_result': None,
        'last_error': None,
    }


# Marks a task as started, unless it's already running - this is the
# concurrency guard: returns False (leaving the existing state untouched)
# if a run of this task is already in progress. In-memory only, so status
# resets on a container restart - an accepted tradeoff, not a bug.
def start(name: str, /) -> bool:
    with _lock:
        if _status.get(name, {}).get('running'):
            return False

        _status[name] = {
            **_empty(),
            'running': True,
            'started_at': _now(),
        }

        return True


# Marks a task as finished, recording its result or error
def finish(
    name: str,
    /,
    *,
    result: Any = None,
    error: Optional[str] = None,
) -> None:
    with _lock:
        _status.setdefault(name, _empty())
        _status[name].update({
            'running': False,
            'finished_at': _now(),
            'last_result': result,
            'last_error': error,
        })


# Current status of a task - a task never run reads as an empty,
# not-running state rather than a missing-key error.
def get(name: str, /) -> dict[str, Any]:
    with _lock:
        return dict(_status.get(name, _empty()))
