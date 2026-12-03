"""US-14 review before submitting, and the time estimate for the progress bar."""
from datetime import timedelta

from django.test import TestCase
from django.utils import timezone

from attempts.models import Attempt, ProgressCounter
from attempts.timing import time_estimate
from reviewer.models import FormField, PracticeForm

from . import test_attempt_api as base


class _Fixtures(TestCase):
    """The attempt API tests' users, forms and helpers, without re-running their tests."""

    setUpTestData = classmethod(base.AttemptApiTests.setUpTestData.__func__)
    setUp = base.AttemptApiTests.setUp
    send, create, attempt = base.AttemptApiTests.send, base.AttemptApiTests.create, base.AttemptApiTests.attempt
    url, save, complete = base.AttemptApiTests.url, base.AttemptApiTests.save, base.AttemptApiTests.complete


class AnswerCheckTests(_Fixtures):
    def check(self, attempt, client=None):
        return self.send("get", self.url(attempt) + "/check", client=client)

    def test_check_reports_what_submitting_would_report_without_submitting(self):
        attempt = self.attempt()
        self.save(attempt, self.name, "A")  # too short
        self.save(attempt, self.email, "not-an-email")
        response = self.check(attempt)
        self.assertEqual(response.status_code, 200, response.data)
        problems = {(item["fieldId"], item["ruleType"]) for item in response.data["validationFeedback"]}
        self.assertIn((str(self.name.pk), "MIN_LENGTH"), problems)
        self.assertIn((str(self.email.pk), "FORMAT"), problems)
        self.assertIn((str(self.checkbox.pk), "REQUIRED"), problems)
        # Nothing is stored or counted: the attempt stays open for corrections.
        attempt.refresh_from_db()
        self.assertEqual(attempt.status, Attempt.Status.IN_PROGRESS)
        self.assertEqual(attempt.validation_feedback, [])
        self.assertEqual(ProgressCounter.objects.get(attempt=attempt).validation_error_count, 0)
        self.assertEqual(self.save(attempt, self.name, "Alex").status_code, 200)

    def test_check_matches_completion(self):
        attempt = self.attempt()
        self.save(attempt, self.name, "A")
        checked = self.check(attempt).data["validationFeedback"]
        self.assertEqual(self.complete(attempt).data["validationFeedback"], checked)

    def test_a_clean_attempt_has_no_problems(self):
        attempt = self.attempt()
        self.save(attempt, self.name, "Alex")
        self.save(attempt, self.checkbox, True)
        self.assertEqual(self.check(attempt).data["validationFeedback"], [])

    def test_only_the_owner_can_check_an_open_attempt(self):
        attempt = self.attempt()
        other = self.client_class(enforce_csrf_checks=True)
        other.force_login(self.users["alex-two"])
        self.assertEqual(self.check(attempt, client=other).status_code, 403)
        self.client.logout()
        self.assertIn(self.check(attempt).status_code, (401, 403))

    def test_a_completed_attempt_cannot_be_checked_again(self):
        attempt = self.attempt()
        self.complete(attempt)
        self.assertEqual(self.check(attempt).status_code, 409)


class TimeEstimateTests(_Fixtures):
    def finished(self, form, seconds, learner="alex-one"):
        now = timezone.now()
        Attempt.objects.create(
            learner=self.users[learner], practice_form=form, status=Attempt.Status.COMPLETED,
            started_at=now - timedelta(seconds=seconds), completed_at=now,
        )

    def test_no_estimate_without_enough_attempts(self):
        self.finished(self.form, 120)
        self.assertIsNone(time_estimate(self.form))
        self.assertIsNone(self.send("get", f"/api/forms/{self.form.pk}").data["time_estimate"])

    def test_median_seconds_per_question_from_this_forms_attempts(self):
        # 6 questions: 60, 120 and 600 seconds are 10, 20 and 100 seconds a question.
        for seconds in (60, 120, 600):
            self.finished(self.form, seconds)
        expected = {"seconds_per_question": 20, "based_on_attempts": 3, "scope": "form"}
        self.assertEqual(time_estimate(self.form), expected)
        self.assertEqual(self.send("get", f"/api/forms/{self.form.pk}").data["time_estimate"], expected)

    def test_attempts_left_open_for_hours_are_ignored(self):
        for seconds in (60, 60, 60, 60 * 60 * 5):
            self.finished(self.form, seconds)
        self.assertEqual(time_estimate(self.form)["based_on_attempts"], 3)
        self.assertEqual(time_estimate(self.form)["seconds_per_question"], 10)

    def test_a_new_form_borrows_the_typical_time_from_other_forms(self):
        for seconds in (30, 40, 50):
            self.finished(self.other_form, seconds)  # one question each
        new = PracticeForm.objects.create(title="New", source_url="https://example.test/new", status="APPROVED")
        FormField.objects.create(practice_form=new, position=1, label="Q", input_type="text")
        self.assertEqual(time_estimate(new), {"seconds_per_question": 40, "based_on_attempts": 3, "scope": "all"})
