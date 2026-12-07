"""How long a question usually takes, from learners' past completed attempts.

Only durations are used: no answer, learner or attempt is exposed. An attempt
left open for hours (the learner walked away) would distort the figure, so
attempts longer than LONGEST_ATTEMPT are left out.
"""
from datetime import timedelta
from statistics import median

from django.db.models import Count

from .models import Attempt

MIN_ATTEMPTS = 3
RECENT_ATTEMPTS = 200
LONGEST_ATTEMPT = timedelta(hours=2)
MIN_SECONDS, MAX_SECONDS = 5, 600


def _seconds_per_question(attempts):
    for attempt in attempts:
        duration = attempt.completed_at - attempt.started_at
        if attempt.question_count and timedelta(0) < duration <= LONGEST_ATTEMPT:
            yield duration.total_seconds() / attempt.question_count


def time_estimate(form):
    """{seconds_per_question, based_on_attempts, scope} or None when there is too little data.

    Attempts on this form are used when there are enough; otherwise attempts
    on every form, as a typical time per question.
    """
    completed = (
        Attempt.objects.filter(status=Attempt.Status.COMPLETED)
        .annotate(question_count=Count("practice_form__fields"))
        .only("started_at", "completed_at")
        .order_by("-completed_at")
    )
    for scope, attempts in (("form", completed.filter(practice_form=form)), ("all", completed)):
        samples = list(_seconds_per_question(attempts[:RECENT_ATTEMPTS]))
        if len(samples) >= MIN_ATTEMPTS:
            seconds = min(max(median(samples), MIN_SECONDS), MAX_SECONDS)
            return {"seconds_per_question": round(seconds), "based_on_attempts": len(samples), "scope": scope}
    return None
