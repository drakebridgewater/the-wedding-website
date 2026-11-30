from django.utils.dateparse import parse_datetime
from rest_framework.decorators import api_view
from rest_framework.response import Response

from activity.feed import build_feed


@api_view(['GET'])
def activity_list(request):
    """GET /activity/api/events/?category=rsvp&limit=30&before=<iso>"""
    try:
        limit = max(1, min(int(request.query_params.get('limit', 30)), 200))
    except ValueError:
        limit = 30
    before = parse_datetime(request.query_params.get('before', '') or '') or None
    items, new_count, last_seen = build_feed(
        request.user, request.query_params.get('category', ''), limit, before=before,
    )
    return Response({
        'new_count': new_count,
        'last_seen_at': last_seen.isoformat() if last_seen else None,
        'results': [i.as_dict() for i in items],
    })


@api_view(['POST'])
def mark_seen(request):
    build_feed(request.user, limit=1, mark_seen=True)
    return Response({'ok': True})
