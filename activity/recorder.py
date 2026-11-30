import logging

from django.contrib.contenttypes.models import ContentType

from activity.context import current_actor
from activity.models import ActivityEvent

logger = logging.getLogger(__name__)


def record(category, verb, summary, *, obj=None, detail='', url='', data=None, actor=None, created_at=None):
    """Write one ActivityEvent. Never raises: the feed must not break a save."""
    actor = actor or current_actor()
    try:
        kwargs = dict(
            category=category,
            verb=verb,
            summary=summary[:300],
            detail=detail or '',
            actor_type=actor.type,
            actor_name=actor.name[:150],
            user_id=actor.user_id,
            url=url[:300],
            data=data or {},
        )
        if obj is not None and obj.pk is not None:
            kwargs['content_type'] = ContentType.objects.get_for_model(obj)
            kwargs['object_id'] = obj.pk
        if created_at is not None:
            kwargs['created_at'] = created_at
        return ActivityEvent.objects.create(**kwargs)
    except Exception:  # pragma: no cover - defensive
        logger.exception('Failed to record activity %s', verb)
        return None
