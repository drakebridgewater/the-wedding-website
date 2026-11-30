"""Read side of the activity feed: filtering, grouping bursts, the 'new' marker."""
from dataclasses import dataclass, field
from datetime import timedelta
from typing import List, Optional

from django.utils import timezone

from activity.models import ActivityEvent, ActivitySeen

# Bursts of the same kind of event (an invitation blast, a Todoist sync that
# closes ten tasks) collapse into one row when they happen within this window.
GROUP_WINDOW = timedelta(minutes=30)
GROUP_LABELS = {
    'party.invitation_sent': 'Invitations sent to {n} parties',
    'party.std_sent': 'Save-the-dates sent to {n} parties',
    'party.status': '{n} parties changed invite status',
    'party.created': '{n} parties added to the guest list',
    'guest.created': '{n} guests added',
    'task.completed': '{n} to-dos completed',
    'task.created': '{n} to-dos added',
}

FILTERS = [
    ('', 'All'),
    ('rsvp', 'RSVPs'),
    ('comment', 'Comments'),
    ('gift', 'Gifts'),
    ('status', 'Status'),
    ('task', 'To-dos'),
    ('guest', 'Guest list'),
    ('vendor', 'Vendors'),
    ('budget', 'Budget'),
]
VALID_FILTERS = {key for key, _ in FILTERS if key}


@dataclass
class FeedItem:
    first: ActivityEvent
    events: List[ActivityEvent] = field(default_factory=list)
    is_new: bool = False

    @property
    def count(self):
        return len(self.events)

    @property
    def summary(self):
        if self.count > 1 and self.first.verb in GROUP_LABELS:
            return GROUP_LABELS[self.first.verb].format(n=self.count)
        return self.first.summary

    @property
    def created_at(self):
        return self.first.created_at

    def as_dict(self):
        e = self.first
        return {
            'id': e.pk,
            'created_at': e.created_at.isoformat(),
            'category': e.category,
            'verb': e.verb,
            'summary': self.summary,
            'detail': e.detail if self.count == 1 else '',
            'actor_type': e.actor_type,
            'actor_name': e.actor_name,
            'url': e.url,
            'count': self.count,
            'is_new': self.is_new,
            'items': [ev.summary for ev in self.events] if self.count > 1 else [],
        }


def _groupable(a: ActivityEvent, b: ActivityEvent) -> bool:
    return (
        a.verb == b.verb
        and a.verb in GROUP_LABELS
        and a.actor_type == b.actor_type
        and a.actor_name == b.actor_name
        and abs(a.created_at - b.created_at) <= GROUP_WINDOW
    )


def group_events(events, since: Optional[timezone.datetime] = None) -> List[FeedItem]:
    items: List[FeedItem] = []
    for ev in events:
        if items and _groupable(items[-1].first, ev):
            items[-1].events.append(ev)
        else:
            items.append(FeedItem(first=ev, events=[ev]))
        if since is not None and ev.created_at > since:
            items[-1].is_new = True
    return items


def recent_events(category: str = '', limit: int = 30, before=None):
    qs = ActivityEvent.objects.all()
    if category in VALID_FILTERS:
        qs = qs.filter(category=category)
    if before is not None:
        qs = qs.filter(created_at__lt=before)
    # Over-fetch so grouped bursts still leave `limit` visible rows.
    return list(qs.select_related('user')[: limit * 4])


def build_feed(user, category: str = '', limit: int = 30, mark_seen: bool = False, before=None):
    """Return (items, new_count, last_seen_at) for a signed-in user."""
    seen = ActivitySeen.objects.filter(user=user).first() if user.is_authenticated else None
    last_seen = seen.last_seen_at if seen else None
    items = group_events(recent_events(category, limit, before), since=last_seen)[:limit]
    new_qs = ActivityEvent.objects.all()
    if last_seen is not None:
        new_qs = new_qs.filter(created_at__gt=last_seen)
    new_count = new_qs.count()
    if mark_seen and user.is_authenticated:
        ActivitySeen.objects.update_or_create(user=user, defaults={'last_seen_at': timezone.now()})
    return items, new_count, last_seen
