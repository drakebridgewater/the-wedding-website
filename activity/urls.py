from django.urls import path

from activity import api_views

app_name = 'activity'

urlpatterns = [
    path('api/events/', api_views.activity_list, name='events'),
    path('api/seen/', api_views.mark_seen, name='seen'),
]
