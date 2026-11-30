from django.conf import settings
from django.contrib.contenttypes.models import ContentType
from django.db import models
from django.utils import timezone


class ActivityEvent(models.Model):
    """One thing that changed on the site, written at the moment it changed.

    Rows are append-only. They are produced by the receivers in
    ``activity/signals.py`` (so every write path - RSVP form, React APIs,
    Django admin, Todoist sync - is covered) and read by the dashboard's
    Activity section.
    """

    RSVP = 'rsvp'
    COMMENT = 'comment'
    GIFT = 'gift'
    STATUS = 'status'
    GUEST = 'guest'
    TASK = 'task'
    VENDOR = 'vendor'
    BUDGET = 'budget'
    CATEGORY_CHOICES = [
        (RSVP, 'RSVP'),
        (COMMENT, 'Comment'),
        (GIFT, 'Gift'),
        (STATUS, 'Status change'),
        (GUEST, 'Guest list'),
        (TASK, 'To-do'),
        (VENDOR, 'Vendor'),
        (BUDGET, 'Budget'),
    ]

    ACTOR_GUEST = 'guest'
    ACTOR_STAFF = 'staff'
    ACTOR_SYSTEM = 'system'
    ACTOR_CHOICES = [
        (ACTOR_GUEST, 'Guest'),
        (ACTOR_STAFF, 'Couple / staff'),
        (ACTOR_SYSTEM, 'System'),
    ]

    created_at = models.DateTimeField(default=timezone.now, db_index=True)
    category = models.CharField(max_length=20, choices=CATEGORY_CHOICES, db_index=True)
    # Machine-readable kind, e.g. "party.rsvp", "task.completed". Used to
    # group bursts (one invitation send to 40 parties) on the dashboard.
    verb = models.CharField(max_length=40, db_index=True)
    summary = models.CharField(max_length=300)
    detail = models.TextField(blank=True)

    actor_type = models.CharField(max_length=10, choices=ACTOR_CHOICES, default=ACTOR_SYSTEM)
    actor_name = models.CharField(max_length=150, blank=True)
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True,
        on_delete=models.SET_NULL, related_name='activity_events',
    )

    content_type = models.ForeignKey(ContentType, null=True, blank=True, on_delete=models.SET_NULL)
    object_id = models.PositiveBigIntegerField(null=True, blank=True)
    url = models.CharField(max_length=300, blank=True)
    data = models.JSONField(default=dict, blank=True)

    class Meta:
        ordering = ['-created_at', '-id']
        indexes = [models.Index(fields=['content_type', 'object_id'])]

    def __str__(self):
        return f'{self.created_at:%Y-%m-%d %H:%M} {self.summary}'


class ActivitySeen(models.Model):
    """When each signed-in user last looked at the feed, for the "new" badge."""

    user = models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='activity_seen')
    last_seen_at = models.DateTimeField(default=timezone.now)

    def __str__(self):
        return f'{self.user} saw activity at {self.last_seen_at:%Y-%m-%d %H:%M}'
