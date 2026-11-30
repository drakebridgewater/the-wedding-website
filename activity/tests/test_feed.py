from datetime import timedelta

from django.contrib.auth.models import User
from django.core.management import call_command
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from activity.context import acting_as, system_actor
from activity.feed import build_feed, group_events
from activity.models import ActivityEvent
from guests.models import Guest, Party
from todos.models import Task
from vendors.models import VenueOption
from wedding.models import FundMessage, Question


class GuestRsvpActivityTest(TestCase):
    def setUp(self):
        self.party = Party.objects.create(name='The Starks', status='invited')
        self.ned = Guest.objects.create(party=self.party, first_name='Ned', last_name='Stark')
        self.cat = Guest.objects.create(party=self.party, first_name='Catelyn', last_name='Stark')

    def rsvp(self, **fields):
        return self.client.post(reverse('invitation', args=[self.party.invitation_id]), fields)

    def test_rsvp_records_one_party_event_and_comment(self):
        self.rsvp(**{
            f'attending-{self.ned.pk}': 'yes',
            f'attending-{self.cat.pk}': 'no',
            'comments': 'Cannot wait!',
        })
        rsvp = ActivityEvent.objects.get(verb='party.rsvp')
        self.assertEqual(rsvp.actor_type, ActivityEvent.ACTOR_GUEST)
        self.assertEqual(rsvp.actor_name, 'The Starks')
        self.assertIn("RSVP'd yes (1 attending)", rsvp.summary)
        self.assertIn('Ned: attending', rsvp.detail)
        self.assertIn('Catelyn: not attending', rsvp.detail)
        comment = ActivityEvent.objects.get(verb='party.comment')
        self.assertEqual(comment.detail, 'Cannot wait!')
        # Guest-level saves during a guest RSVP don't add their own rows.
        self.assertFalse(ActivityEvent.objects.filter(verb='guest.attending').exists())
        # First visit counts as opening the invitation.
        self.assertTrue(ActivityEvent.objects.filter(verb='party.invitation_opened').exists())

    def test_second_comment_records_only_new_text(self):
        self.rsvp(**{f'attending-{self.ned.pk}': 'yes', 'comments': 'First'})
        self.rsvp(**{f'attending-{self.ned.pk}': 'yes', 'comments': 'Second'})
        details = list(ActivityEvent.objects.filter(verb='party.comment').order_by('id').values_list('detail', flat=True))
        self.assertEqual(details, ['First', 'Second'])
        latest = ActivityEvent.objects.filter(verb='party.rsvp').first()
        self.assertIn('changed their RSVP', latest.summary)


class StaffAndSystemActivityTest(TestCase):
    def setUp(self):
        self.user = User.objects.create_user('drake', password='x', first_name='Drake')
        self.client.force_login(self.user)

    def test_status_change_is_credited_to_signed_in_user(self):
        party = Party.objects.create(name='The Tullys')
        self.client.get(reverse('dashboard'))  # any request sets the actor
        from activity.context import Actor, acting_as as act
        with act(Actor(ActivityEvent.ACTOR_STAFF, 'Drake', self.user.pk)):
            party.status = 'invited'
            party.save()
        ev = ActivityEvent.objects.get(verb='party.status')
        self.assertEqual(ev.summary, 'The Tullys: Planned → Invited')
        self.assertEqual(ev.user, self.user)

    def test_question_and_fund_message(self):
        Question.objects.create(name='Arya', question_text='Is there parking?')
        FundMessage.objects.create(name='Sansa', message='Have fun!')
        self.assertEqual(ActivityEvent.objects.get(verb='question.asked').category, 'comment')
        gift = ActivityEvent.objects.get(verb='fund.message')
        self.assertEqual(gift.category, 'gift')
        self.assertEqual(gift.detail, 'Have fun!')

    def test_task_completion_from_sync(self):
        task = Task.objects.create(external_id='1', title='Book DJ')
        with acting_as(system_actor('Todoist')):
            task.status = 2
            task.save()
        ev = ActivityEvent.objects.get(verb='task.completed')
        self.assertEqual(ev.actor_name, 'Todoist')
        # Created by sync (system actor default here) -> no "new to-do" row.
        self.assertFalse(ActivityEvent.objects.filter(verb='task.created').exists())

    def test_vendor_chosen(self):
        v = VenueOption.objects.create(name='Shepherdsfield')
        v.is_chosen = True
        v.save()
        self.assertEqual(ActivityEvent.objects.get(verb='vendor.chosen').summary,
                         'Chose Shepherdsfield as your venue')

    def test_dashboard_shows_feed_and_marks_seen(self):
        FundMessage.objects.create(name='Sansa', message='Have fun!')
        resp = self.client.get(reverse('dashboard'))
        self.assertContains(resp, 'Recent activity')
        self.assertContains(resp, 'Sansa left a honeymoon fund message')
        self.assertContains(resp, '1 new since your last visit')
        resp = self.client.get(reverse('dashboard'))
        self.assertNotContains(resp, 'new since your last visit')

    def test_api_requires_login_and_filters(self):
        Question.objects.create(name='Arya', question_text='Parking?')
        FundMessage.objects.create(name='Sansa', message='Hi')
        data = self.client.get('/activity/api/events/?category=gift').json()
        self.assertEqual([r['verb'] for r in data['results']], ['fund.message'])
        self.client.logout()
        self.assertEqual(self.client.get('/activity/api/events/').status_code, 403)


class GroupingAndBackfillTest(TestCase):
    def test_burst_of_sends_collapses(self):
        now = timezone.now()
        evs = [ActivityEvent(verb='party.invitation_sent', category='status', summary=f'Invitation sent to P{i}',
                             created_at=now - timedelta(minutes=i)) for i in range(5)]
        evs.append(ActivityEvent(verb='fund.message', category='gift', summary='x', created_at=now - timedelta(hours=1)))
        items = group_events(evs)
        self.assertEqual(len(items), 2)
        self.assertEqual(items[0].summary, 'Invitations sent to 5 parties')

    def test_backfill_is_idempotent(self):
        p = Party.objects.create(name='The Freys', is_attending=False, rsvp_responded_at=timezone.now())
        ActivityEvent.objects.all().delete()
        call_command('backfill_activity', stdout=open('/dev/null', 'w'))
        call_command('backfill_activity', stdout=open('/dev/null', 'w'))
        self.assertEqual(ActivityEvent.objects.filter(verb='party.rsvp', object_id=p.pk).count(), 1)
