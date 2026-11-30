"""Turn model saves into ActivityEvent rows.

Pattern: a pre_save receiver snapshots the tracked fields as they are in the
database (one small query, only for rows that already exist), and a post_save
receiver compares and records. Anything that bypasses save() - QuerySet.update,
bulk_create - is invisible here, so code paths we care about use save().
"""
from django.db.models.signals import post_save, pre_save
from django.dispatch import receiver
from django.urls import NoReverseMatch, reverse

from activity.models import ActivityEvent as E
from activity.recorder import record
from activity.context import current_actor

SNAPSHOT_ATTR = '_activity_before'


def _url(name, *args):
    try:
        return reverse(name, args=args)
    except NoReverseMatch:
        return ''


def _admin_url(obj):
    meta = obj._meta
    return _url(f'admin:{meta.app_label}_{meta.model_name}_change', obj.pk)


def _snapshot(sender, instance, fields):
    if instance.pk is None:
        setattr(instance, SNAPSHOT_ATTR, None)
        return
    row = sender.objects.filter(pk=instance.pk).values(*fields).first()
    setattr(instance, SNAPSHOT_ATTR, row)


def _before(instance):
    return getattr(instance, SNAPSHOT_ATTR, None)


def _changed(before, instance, field):
    return before is not None and before.get(field) != getattr(instance, field)


def _is_staff_actor():
    return current_actor().type == E.ACTOR_STAFF


def _is_guest_actor():
    return current_actor().type == E.ACTOR_GUEST


def _new_comment_text(old, new):
    """RSVP comments are appended as "old; new". Return just the new part."""
    old, new = (old or '').strip(), (new or '').strip()
    if not new or new == old:
        return ''
    if old and new.startswith(old):
        return new[len(old):].lstrip('; ').strip()
    return new


# ── Guests: Party ────────────────────────────────────────────────────────────

PARTY_FIELDS = [
    'status', 'is_attending', 'rsvp_responded_at', 'comments',
    'invitation_sent', 'invitation_opened', 'save_the_date_sent', 'save_the_date_opened',
]


def _rsvp_lines(party):
    from guests.models import MealOption
    meals = MealOption.label_map()
    lines = []
    for g in party.guest_set.order_by('is_child', 'pk'):
        if g.is_attending is None:
            state = 'no answer'
        elif g.is_attending:
            state = 'attending'
            if g.meal:
                state += f', {meals.get(g.meal, g.meal)}'
        else:
            state = 'not attending'
        line = f'{g.first_name}: {state}'
        if g.is_attending and g.dietary_restrictions:
            line += f' (diet: {g.dietary_restrictions})'
        lines.append(line)
    if party.plus_one_count:
        lines.append(f'+{party.plus_one_count} plus one')
    return lines


def _attending_count(party):
    return party.guest_set.filter(is_attending=True).count() + (party.plus_one_count or 0)


@receiver(pre_save, sender='guests.Party', dispatch_uid='activity_party_pre')
def party_pre_save(sender, instance, **kwargs):
    _snapshot(sender, instance, PARTY_FIELDS)


@receiver(post_save, sender='guests.Party', dispatch_uid='activity_party_post')
def party_post_save(sender, instance, created, **kwargs):
    party = instance
    url = _url('manage')
    if created:
        if current_actor().type != E.ACTOR_SYSTEM:  # skip CSV imports
            record(E.GUEST, 'party.created', f'Added {party.name} to the guest list', obj=party, url=url)
        return
    before = _before(party)
    if before is None:
        return

    if _changed(before, party, 'status'):
        labels = dict(sender._meta.get_field('status').choices)
        record(
            E.STATUS, 'party.status',
            f'{party.name}: {labels.get(before["status"], before["status"])} → {party.get_status_display()}',
            obj=party, url=url,
            data={'from': before['status'], 'to': party.status},
        )

    if _changed(before, party, 'rsvp_responded_at') or _changed(before, party, 'is_attending'):
        count = _attending_count(party)
        who = f'{party.name}'
        if party.is_attending:
            summary = f'{who} RSVP\'d yes ({count} attending)'
        elif party.is_attending is False:
            summary = f'{who} RSVP\'d no'
        else:
            summary = f'{who}\'s RSVP was cleared'
        if before.get('rsvp_responded_at') and party.is_attending is not None:
            summary = summary.replace('RSVP\'d', 'changed their RSVP to', 1)
        if _is_staff_actor():
            summary = f'RSVP updated for {party.name}: ' + (
                f'yes ({count} attending)' if party.is_attending
                else 'no' if party.is_attending is False else 'cleared'
            )
        record(
            E.RSVP, 'party.rsvp', summary, obj=party, url=url,
            detail='\n'.join(_rsvp_lines(party)),
            data={'is_attending': party.is_attending, 'attending_count': count},
        )

    if _changed(before, party, 'comments'):
        text = _new_comment_text(before.get('comments'), party.comments)
        if text:
            summary = (f'{party.name} left a comment' if not _is_staff_actor()
                       else f'Comment on {party.name} edited')
            record(E.COMMENT, 'party.comment', summary, obj=party, url=url, detail=text)

    for field, verb, phrase in [
        ('invitation_sent', 'party.invitation_sent', 'Invitation sent to {}'),
        ('save_the_date_sent', 'party.std_sent', 'Save-the-date sent to {}'),
        ('invitation_opened', 'party.invitation_opened', '{} opened their invitation'),
        ('save_the_date_opened', 'party.std_opened', '{} opened their save-the-date'),
    ]:
        if before.get(field) is None and getattr(party, field) is not None:
            record(E.STATUS, verb, phrase.format(party.name), obj=party, url=url)


# ── Guests: Guest (staff edits only; guest RSVPs are summarised per party) ──

GUEST_FIELDS = ['is_attending', 'party_id']


@receiver(pre_save, sender='guests.Guest', dispatch_uid='activity_guest_pre')
def guest_pre_save(sender, instance, **kwargs):
    if _is_staff_actor():
        _snapshot(sender, instance, GUEST_FIELDS)


@receiver(post_save, sender='guests.Guest', dispatch_uid='activity_guest_post')
def guest_post_save(sender, instance, created, **kwargs):
    if not _is_staff_actor():
        return
    url = _url('manage')
    if created:
        party = f' to {instance.party.name}' if instance.party_id else ''
        record(E.GUEST, 'guest.created', f'Added guest {instance.name.strip()}{party}', obj=instance, url=url)
        return
    before = _before(instance)
    if _changed(before, instance, 'is_attending'):
        state = {True: 'attending', False: 'not attending', None: 'no answer'}[instance.is_attending]
        record(E.RSVP, 'guest.attending', f'Marked {instance.name.strip()} as {state}', obj=instance, url=url)


@receiver(post_save, sender='guests.ContactUpdate', dispatch_uid='activity_contact_update')
def contact_update_post_save(sender, instance, created, **kwargs):
    if not created:
        return
    labels = sorted({c.get('label') or c.get('field', '') for c in instance.changes or []} - {''})
    record(
        E.GUEST, 'party.contact_update',
        f'{instance.party.name} updated their contact details',
        obj=instance.party, url=_admin_url(instance),
        detail=', '.join(labels),
    )


# ── Public site: questions and honeymoon fund messages ──────────────────────

@receiver(pre_save, sender='wedding.Question', dispatch_uid='activity_question_pre')
def question_pre_save(sender, instance, **kwargs):
    _snapshot(sender, instance, ['answer', 'is_approved'])


@receiver(post_save, sender='wedding.Question', dispatch_uid='activity_question_post')
def question_post_save(sender, instance, created, **kwargs):
    who = instance.name or 'Someone'
    if created:
        record(E.COMMENT, 'question.asked', f'{who} asked a question', obj=instance,
               url=_admin_url(instance), detail=instance.question_text)
        return
    before = _before(instance)
    if before and not (before.get('answer') or '').strip() and (instance.answer or '').strip():
        record(E.STATUS, 'question.answered', f'Answered {who}\'s question', obj=instance,
               url=_admin_url(instance), detail=instance.answer)
    if _changed(before, instance, 'is_approved') and instance.is_approved:
        record(E.STATUS, 'question.approved', f'Published {who}\'s question on the site', obj=instance,
               url=_admin_url(instance))


@receiver(post_save, sender='wedding.FundMessage', dispatch_uid='activity_fund_message')
def fund_message_post_save(sender, instance, created, **kwargs):
    if created:
        who = instance.name or 'Someone'
        record(E.GIFT, 'fund.message', f'{who} left a honeymoon fund message', obj=instance,
               url=_admin_url(instance), detail=instance.message)


# ── To-dos ───────────────────────────────────────────────────────────────────

@receiver(pre_save, sender='todos.Task', dispatch_uid='activity_task_pre')
def task_pre_save(sender, instance, **kwargs):
    _snapshot(sender, instance, ['status'])


@receiver(post_save, sender='todos.Task', dispatch_uid='activity_task_post')
def task_post_save(sender, instance, created, **kwargs):
    url = _url('todos:todos')
    if created:
        # Tasks pulled in by a sync already existed elsewhere; only note ones
        # made here.
        if current_actor().type == E.ACTOR_STAFF:
            record(E.TASK, 'task.created', f'New to-do: {instance.title}', obj=instance, url=url)
        return
    before = _before(instance)
    if _changed(before, instance, 'status'):
        if instance.status == 2:
            record(E.TASK, 'task.completed', f'Completed: {instance.title}', obj=instance, url=url)
        elif before['status'] == 2:
            record(E.TASK, 'task.reopened', f'Reopened: {instance.title}', obj=instance, url=url)


# ── Vendors: choosing one ────────────────────────────────────────────────────

VENDOR_MODELS = {
    'VenueOption': ('venue', 'vendors:venue'),
    'CatererOption': ('caterer', 'vendors:caterer'),
    'CakeOption': ('cake', 'vendors:cake'),
    'FloristOption': ('florist', 'vendors:florist'),
    'EntertainmentOption': ('entertainment', 'vendors:entertainment'),
}


def vendor_pre_save(sender, instance, **kwargs):
    _snapshot(sender, instance, ['is_chosen'])


def vendor_post_save(sender, instance, created, **kwargs):
    label, url_name = VENDOR_MODELS[sender.__name__]
    url = _url(url_name)
    before = _before(instance)
    became_chosen = (created and instance.is_chosen) or (
        _changed(before, instance, 'is_chosen') and instance.is_chosen)
    if became_chosen:
        record(E.VENDOR, 'vendor.chosen', f'Chose {instance.name} as your {label}', obj=instance, url=url,
               data={'vendor_type': label})
    elif _changed(before, instance, 'is_chosen'):
        record(E.VENDOR, 'vendor.unchosen', f'{instance.name} is no longer your {label}', obj=instance, url=url,
               data={'vendor_type': label})


def _connect_vendor_models():
    for name in VENDOR_MODELS:
        pre_save.connect(vendor_pre_save, sender=f'vendors.{name}', dispatch_uid=f'activity_{name}_pre')
        post_save.connect(vendor_post_save, sender=f'vendors.{name}', dispatch_uid=f'activity_{name}_post')


_connect_vendor_models()


# ── Budget ───────────────────────────────────────────────────────────────────

@receiver(post_save, sender='budget.Expense', dispatch_uid='activity_expense')
def expense_post_save(sender, instance, created, **kwargs):
    if created:
        record(E.BUDGET, 'budget.payment',
               f'Payment logged: {instance.amount} for {instance.budget_item.description}',
               obj=instance, url=_url('budget:budget'), detail=instance.description)


@receiver(pre_save, sender='budget.BudgetLineItem', dispatch_uid='activity_budget_item_pre')
def budget_item_pre_save(sender, instance, **kwargs):
    _snapshot(sender, instance, ['is_paid'])


@receiver(post_save, sender='budget.BudgetLineItem', dispatch_uid='activity_budget_item_post')
def budget_item_post_save(sender, instance, created, **kwargs):
    before = _before(instance)
    if _changed(before, instance, 'is_paid'):
        state = 'paid' if instance.is_paid else 'unpaid'
        record(E.BUDGET, 'budget.paid', f'Marked {instance.description} as {state}', obj=instance,
               url=_url('budget:budget'))
