"""The Sprint 5 learner journey for a form imported from a local fixture."""

from django.contrib.auth.models import Group, User
from django.test import TestCase
from django.urls import reverse
from rest_framework import status
from rest_framework.test import APIClient

from accounts.identity import LEARNER
from reviewer.models import FormStatus
from reviewer.permissions import FORM_REVIEWER_GROUP


class ImportedFormSubmissionJourneyTests(TestCase):
    """An imported schema must remain usable from review through submission."""

    def setUp(self):
        self.reviewer = User.objects.create_user(username="reviewer", password="test-password")
        self.reviewer.groups.add(Group.objects.create(name=FORM_REVIEWER_GROUP))
        self.learner = User.objects.create_user(username="maya", password="test-password")
        self.learner.groups.add(Group.objects.create(name=LEARNER))

        self.reviewer_client = APIClient()
        self.reviewer_client.force_authenticate(self.reviewer)
        self.learner_client = APIClient(enforce_csrf_checks=True)
        self.learner_client.force_login(self.learner)
        self.learner_client.get("/api/session")

    def send_as_learner(self, method, url, data=None):
        token = self.learner_client.cookies["csrftoken"].value
        return getattr(self.learner_client, method)(
            url, data, format="json", HTTP_X_CSRFTOKEN=token,
        )

    def import_local_fixture(self):
        # This schema mirrors test19_practice_submission.html, which the real
        # extension captures in Form_Scrapper_Extension/tests/e2e/import.spec.mjs.
        return self.reviewer_client.post(
            reverse("form-extraction"),
            {
                "title": "Community Program Application",
                "source_url": "http://localhost:4317/test19_practice_submission.html",
                "categories": ["Community"],
                "fields": [
                    {"position": 1, "label": "Full name", "input_type": "text", "required": True,
                     "validation": {"minLength": 2, "maxLength": 80}},
                    {"position": 2, "label": "Email address", "input_type": "email", "required": True},
                    {"position": 3, "label": "Preferred contact method", "input_type": "select",
                     "validation": {"allowedValues": ["Email", "Phone"]}},
                ],
            },
            format="json",
        )

    def test_imported_form_can_be_approved_discovered_resumed_and_submitted(self):
        imported = self.import_local_fixture()
        self.assertEqual(imported.status_code, status.HTTP_201_CREATED, imported.data)
        form_id = imported.data["id"]
        self.assertEqual(imported.data["status"], FormStatus.AWAITING_REVIEW)

        # Learners cannot discover an imported form until a reviewer approves it.
        unavailable = self.learner_client.get(f"/api/forms/{form_id}")
        self.assertEqual(unavailable.status_code, status.HTTP_403_FORBIDDEN)
        self.assertEqual(unavailable.data["error"], "FORM_NOT_APPROVED")

        approved = self.reviewer_client.post(
            reverse("review-form-decision", kwargs={"form_id": form_id}),
            {"decision": "APPROVE"}, format="json",
        )
        self.assertEqual(approved.status_code, status.HTTP_200_OK, approved.data)
        self.assertEqual(approved.data["status"], FormStatus.APPROVED)

        catalog = self.learner_client.get("/api/forms", {"keyword": "community"})
        self.assertEqual(catalog.status_code, status.HTTP_200_OK)
        self.assertEqual([form["id"] for form in catalog.data], [form_id])

        form = self.learner_client.get(f"/api/forms/{form_id}")
        self.assertEqual(form.status_code, status.HTTP_200_OK, form.data)
        fields = {field["label"]: field["id"] for field in form.data["fields"]}

        started = self.send_as_learner("post", "/api/attempts", {"formId": form_id})
        self.assertEqual(started.status_code, status.HTTP_201_CREATED, started.data)
        attempt_id = started.data["id"]

        # Saving answers is the backend half of autosave. A fresh GET models a reload.
        for label, value in (("Full name", "Maya Learner"), ("Email address", "maya@example.test"),
                             ("Preferred contact method", "Email")):
            saved = self.send_as_learner(
                "patch", f"/api/attempts/{attempt_id}/answers/{fields[label]}", {"value": value},
            )
            self.assertEqual(saved.status_code, status.HTTP_200_OK, saved.data)

        reloaded = self.learner_client.get(f"/api/attempts/{attempt_id}")
        self.assertEqual(reloaded.status_code, status.HTTP_200_OK, reloaded.data)
        self.assertEqual(
            {answer["fieldId"]: answer["value"] for answer in reloaded.data["answers"]},
            {fields["Full name"]: "Maya Learner", fields["Email address"]: "maya@example.test",
             fields["Preferred contact method"]: "Email"},
        )

        submitted = self.send_as_learner("post", f"/api/attempts/{attempt_id}/completion", {})
        self.assertEqual(submitted.status_code, status.HTTP_200_OK, submitted.data)
        self.assertEqual(submitted.data["status"], "COMPLETED")
        self.assertEqual(submitted.data["validationFeedback"], [])
