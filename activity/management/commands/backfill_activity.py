"""Seed the activity feed from timestamps that already exist in the database.

Safe to run repeatedly: it does nothing once any backfilled row exists.
Runs automatically from deploy/entrypoint.sh after migrations.
"""
from django.core.management.base import BaseCommand

from activity.context import acting_as, system_actor
from activity.models import ActivityEvent as E
from activity.recorder import record
from activity.signals import _admin_url, _url


class Command(BaseCommand):
    help = 'Create activity events for past RSVPs, questions, fund messages, contact updates and payments.'

    def add_arguments(self, parser):
        parser.add_argument('--force', action='store_true', help='Run even if a backfill already happened.')

    def handle(self, *args, force=False, **options):
        if not force and E.objects.filter(data__backfilled=True).exists():
            self.stdout.write('Activity already backfilled; skipping.')
            return

        from budget.models import Expense
        from guests.models import ContactUpdate, Party
        from wedding.models import FundMessage, Question

        n = 0
        bf = {'backfilled': True}
        with acting_as(system_actor('History')):
            for p in Party.objects.exclude(rsvp_responded_at=None):
                attending = p.guest_set.filter(is_attending=True).count() + (p.plus_one_count or 0)
                summary = (f"{p.name} RSVP'd yes ({attending} attending)" if p.is_attending
                           else f"{p.name} RSVP'd no")
                record(E.RSVP, 'party.rsvp', summary, obj=p, url=_url('manage'),
                       created_at=p.rsvp_responded_at, data=bf)
                n += 1
                if (p.comments or '').strip():
                    record(E.COMMENT, 'party.comment', f'{p.name} left a comment', obj=p,
                           url=_url('manage'), detail=p.comments.strip(),
                           created_at=p.rsvp_responded_at, data=bf)
                    n += 1
            for field, verb, phrase in [
                ('invitation_opened', 'party.invitation_opened', '{} opened their invitation'),
                ('save_the_date_opened', 'party.std_opened', '{} opened their save-the-date'),
                ('invitation_sent', 'party.invitation_sent', 'Invitation sent to {}'),
                ('save_the_date_sent', 'party.std_sent', 'Save-the-date sent to {}'),
            ]:
                for p in Party.objects.exclude(**{field: None}):
                    record(E.STATUS, verb, phrase.format(p.name), obj=p, url=_url('manage'),
                           created_at=getattr(p, field), data=bf)
                    n += 1
            for q in Question.objects.all():
                record(E.COMMENT, 'question.asked', f'{q.name or "Someone"} asked a question', obj=q,
                       url=_admin_url(q), detail=q.question_text, created_at=q.created_at, data=bf)
                n += 1
            for m in FundMessage.objects.all():
                record(E.GIFT, 'fund.message', f'{m.name or "Someone"} left a honeymoon fund message', obj=m,
                       url=_admin_url(m), detail=m.message, created_at=m.created_at, data=bf)
                n += 1
            for cu in ContactUpdate.objects.select_related('party'):
                labels = sorted({c.get('label') or c.get('field', '') for c in cu.changes or []} - {''})
                record(E.GUEST, 'party.contact_update', f'{cu.party.name} updated their contact details',
                       obj=cu.party, url=_admin_url(cu), detail=', '.join(labels),
                       created_at=cu.submitted_at, data=bf)
                n += 1
            for ex in Expense.objects.select_related('budget_item'):
                record(E.BUDGET, 'budget.payment',
                       f'Payment logged: {ex.amount} for {ex.budget_item.description}', obj=ex,
                       url=_url('budget:budget'), detail=ex.description, created_at=ex.created_at, data=bf)
                n += 1
        self.stdout.write(self.style.SUCCESS(f'Backfilled {n} activity events.'))
