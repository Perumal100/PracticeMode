"""US-24: learners report problems with practice forms; Form Reviewers investigate and answer them."""
from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group

from instructors.models import FormChangeRequest
from reviewer.models import FormField, PracticeForm

from .test_instructors import InstructorTestCase

REPORTS = "/api/form-reports"
REVIEW = "/api/review/change-requests"


class LearnerReportTests(InstructorTestCase):
    def setUp(self):
        self.maya = self.client_for(self.learner)
        self.rita = self.client_for(self.reviewer)

    def report(self, client=None, **changes):
        body = {"formId": str(self.form.pk), "fieldId": str(self.field.pk), "description": "The date field will not accept my birthday.", **changes}
        return self.send(client or self.maya, "post", REPORTS, body)

    def act(self, change_id, action, response, client=None):
        return self.send(client or self.rita, "post", f"{REVIEW}/{change_id}/{action}", {"response": response})

    def test_learner_submits_a_report_linked_to_the_form_and_themselves(self):
        response = self.report()
        self.assertEqual(response.status_code, 201)
        created = response.data
        self.assertEqual((created["status"], created["reporterRole"], created["reporterName"], created["formId"], created["formTitle"], created["fieldLabel"]),
                         ("OPEN", "LEARNER", "Maya", str(self.form.pk), "Warehouse application", "Full name"))
        self.assertIsNotNone(created["createdAt"])
        stored = FormChangeRequest.objects.get()
        self.assertEqual((stored.reported_by, stored.practice_form, stored.reporter_role), (self.learner, self.form, "LEARNER"))
        self.assertEqual([row["id"] for row in self.maya.get(REPORTS).data], [created["id"]])

    def test_learner_sees_only_their_own_reports(self):
        other = get_user_model().objects.create_user(username="sam", first_name="Sam")
        other.groups.add(Group.objects.get(name="LEARNER"))
        self.report(self.client_for(other))
        mine = self.report().data
        self.assertEqual([row["id"] for row in self.maya.get(REPORTS).data], [mine["id"]])

    def test_reviewer_sees_learner_reports_in_the_change_request_queue(self):
        created = self.report().data
        queue = self.rita.get(REVIEW, {"status": "OPEN"}).data
        self.assertEqual([(row["id"], row["reporterRole"], row["formTitle"], row["instructorName"]) for row in queue],
                         [(created["id"], "LEARNER", "Warehouse application", "Maya")])

    def test_reviewer_saves_investigation_then_resolution_notes(self):
        created = self.report().data
        investigating = self.act(created["id"], "investigate", "Checking the real form's date format.")
        self.assertEqual(investigating.status_code, 200)
        self.assertEqual((investigating.data["status"], investigating.data["response"], investigating.data["resolvedBy"]),
                         ("INVESTIGATING", "Checking the real form's date format.", None))
        self.assertGreaterEqual(investigating.data["updatedAt"], created["updatedAt"])
        self.assertEqual([row["id"] for row in self.rita.get(REVIEW, {"status": "INVESTIGATING"}).data], [created["id"]])
        # A second note while still investigating is saved too.
        self.assertEqual(self.act(created["id"], "investigate", "Reproduced; revising the form.").data["response"], "Reproduced; revising the form.")
        resolved = self.act(created["id"], "resolve", "Fixed in version 2.").data
        self.assertEqual((resolved["status"], resolved["response"], resolved["resolvedBy"]), ("RESOLVED", "Fixed in version 2.", "Rita"))
        self.assertIsNotNone(resolved["resolvedAt"])
        mine = self.maya.get(REPORTS).data[0]
        self.assertEqual((mine["status"], mine["response"]), ("RESOLVED", "Fixed in version 2."))
        # Closed reports cannot be reopened for investigation.
        self.assertEqual(self.act(created["id"], "investigate", "Again").status_code, 409)

    def test_learner_cannot_change_status_or_notes(self):
        created = self.report().data
        for action in ("investigate", "resolve", "decline"):
            self.assertEqual(self.act(created["id"], action, "I fixed it myself.", client=self.maya).status_code, 403)
        self.assertEqual(self.maya.get(REVIEW).status_code, 403)
        for method in ("patch", "put", "delete"):
            self.assertEqual(self.send(self.maya, method, REPORTS, {"status": "RESOLVED"}).status_code, 405)
        stored = FormChangeRequest.objects.get()
        self.assertEqual((stored.status, stored.response), ("OPEN", ""))

    def test_unauthenticated_access_is_blocked(self):
        created = self.report().data
        guest = self.client_for()
        self.assertEqual(guest.get(REPORTS).status_code, 401)
        self.assertEqual(self.report(guest).status_code, 401)
        self.assertEqual(guest.get(REVIEW).status_code, 401)
        self.assertEqual(self.act(created["id"], "investigate", "x", client=guest).status_code, 401)
        self.assertEqual(FormChangeRequest.objects.get().status, "OPEN")

    def test_only_learners_use_the_learner_endpoint(self):
        self.assertEqual(self.rita.get(REPORTS).status_code, 403)
        self.assertEqual(self.report(self.rita).status_code, 403)
        self.assertFalse(FormChangeRequest.objects.exists())

    def test_invalid_learner_reports_are_refused(self):
        other = PracticeForm.objects.create(title="Other", source_url="https://example.test/o", status="APPROVED")
        foreign = FormField.objects.create(practice_form=other, position=1, label="X", input_type="text")
        draft = PracticeForm.objects.create(title="Draft", source_url="https://example.test/d")
        self.assertEqual(self.report(description=" ").status_code, 400)
        self.assertEqual(self.report(fieldId=str(foreign.pk)).status_code, 400)
        self.assertEqual(self.report(formId=str(draft.pk), fieldId=None).status_code, 404)
        self.assertEqual(self.report(status="RESOLVED").status_code, 400)
        self.assertFalse(FormChangeRequest.objects.exists())
        self.assertEqual(self.report(fieldId=None).data["fieldLabel"], "")

    def test_investigation_note_is_required(self):
        created = self.report().data
        self.assertEqual(self.act(created["id"], "investigate", "").status_code, 400)
        self.assertEqual(FormChangeRequest.objects.get().status, "OPEN")
