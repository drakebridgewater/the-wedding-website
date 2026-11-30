"""Who is making the current change.

The middleware stores the actor for the life of a request in a ContextVar, so
the signal receivers (which only see a model instance) can say whether a change
came from a guest, from Drake/Shawna, or from a background sync. Code that runs
outside a request, or that applies changes made somewhere else (Todoist sync),
wraps itself in ``acting_as(...)``.
"""
from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass
from typing import Optional

from activity.models import ActivityEvent


@dataclass(frozen=True)
class Actor:
    type: str
    name: str = ''
    user_id: Optional[int] = None


SYSTEM = Actor(ActivityEvent.ACTOR_SYSTEM, 'System')

# An explicit override (acting_as) wins; otherwise the actor is worked out
# from the current request at the moment of the change, because a guest's
# party is only known after the view has run grant_party_access().
_current: ContextVar[Optional[Actor]] = ContextVar('activity_actor', default=None)
_request: ContextVar[object] = ContextVar('activity_request', default=None)


def current_actor() -> Actor:
    actor = _current.get()
    if actor is not None:
        return actor
    request = _request.get()
    if request is not None:
        return actor_for_request(request)
    return SYSTEM


@contextmanager
def acting_as(actor: Actor):
    token = _current.set(actor)
    try:
        yield actor
    finally:
        _current.reset(token)


def system_actor(name: str) -> Actor:
    return Actor(ActivityEvent.ACTOR_SYSTEM, name)


def actor_for_request(request) -> Actor:
    user = getattr(request, 'user', None)
    if user is not None and user.is_authenticated:
        return Actor(
            ActivityEvent.ACTOR_STAFF,
            user.get_full_name() or user.get_username(),
            user.pk,
        )
    # Lazy import: guests.access imports guests.models.
    from guests.access import get_guest_party
    party = get_guest_party(request) if hasattr(request, 'session') else None
    return Actor(ActivityEvent.ACTOR_GUEST, party.name if party else 'A guest')


class ActivityActorMiddleware:
    """Must come after AuthenticationMiddleware."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        token = _request.set(request)
        try:
            return self.get_response(request)
        finally:
            _request.reset(token)
