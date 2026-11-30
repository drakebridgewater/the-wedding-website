from django.apps import AppConfig


class ActivityConfig(AppConfig):
    default_auto_field = 'django.db.models.BigAutoField'
    name = 'activity'
    verbose_name = 'Activity feed'

    def ready(self):
        from activity import signals  # noqa: F401  (connects receivers)
