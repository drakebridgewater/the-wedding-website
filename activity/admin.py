from django.contrib import admin

from activity.models import ActivityEvent, ActivitySeen


@admin.register(ActivityEvent)
class ActivityEventAdmin(admin.ModelAdmin):
    list_display = ['created_at', 'category', 'summary', 'actor_type', 'actor_name']
    list_filter = ['category', 'actor_type', 'verb']
    search_fields = ['summary', 'detail', 'actor_name']
    date_hierarchy = 'created_at'
    readonly_fields = [f.name for f in ActivityEvent._meta.fields]

    def has_add_permission(self, request):
        return False


admin.site.register(ActivitySeen)
