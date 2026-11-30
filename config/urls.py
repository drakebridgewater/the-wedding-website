from django.contrib import admin
from django.urls import path, include
from django.conf import settings
from django.conf.urls.static import static

from sso import views as sso_views


urlpatterns = [
    # Sign-in routes come first so they win over the stock auth/admin ones.
    path('', include('sso.urls')),
    path('accounts/login/', sso_views.login_entry, name='login'),
    path('accounts/logout/', sso_views.logout_view, name='logout'),
    path('admin/login/', sso_views.login_entry),
    path('', include('wedding.urls')),
    path('', include('guests.urls')),
    path('', include('dashboard.urls')),
    path('budget/', include('budget.urls', namespace='budget')),
    path('seating/', include('seating.urls', namespace='seating')),
    path('schedule/', include('schedule.urls', namespace='schedule')),
    path('todos/', include('todos.urls', namespace='todos')),
    path('notes/', include('notes.urls', namespace='notes')),
    path('ideas/', include('ideas.urls', namespace='ideas')),
    path('vendors/', include('vendors.urls', namespace='vendors')),
    path('music/', include('music.urls', namespace='music')),
    path('drive/', include('drive_sync.urls', namespace='drive_sync')),
    path('activity/', include('activity.urls', namespace='activity')),
    path('admin/', admin.site.urls),
    path('accounts/', include('django.contrib.auth.urls')),
]

if settings.DEBUG:
    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)
