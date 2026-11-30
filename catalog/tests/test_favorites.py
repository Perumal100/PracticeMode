"""US-21: learners save favourite practice forms."""
import uuid

from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group
from django.test import TestCase
from django.urls import reverse
from rest_framework.test import APIClient

from catalog.models import FavoriteForm
from reviewer.models import FormStatus, PracticeForm


class FavoriteTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        model = get_user_model()
        groups = {role: Group.objects.create(name=role) for role in ("LEARNER", "INSTRUCTOR", "FORM_REVIEWER")}

        def make(username, role):
            user = model._default_manager.create_user(**{model.USERNAME_FIELD: username})
            user.groups.add(groups[role])
            return user

        cls.learner = make("learner-one", "LEARNER")
        cls.other_learner = make("learner-two", "LEARNER")
        cls.reviewer = make("reviewer", "FORM_REVIEWER")
        cls.instructor = make("instructor", "INSTRUCTOR")
        cls.form = PracticeForm.objects.create(
            id=uuid.UUID(int=1), title="Housing application", status=FormStatus.APPROVED,
            source_url="https://private-source.example/housing", categories=["Housing"],
        )
        cls.second = PracticeForm.objects.create(
            id=uuid.UUID(int=2), title="Job application", status=FormStatus.APPROVED,
            source_url="https://private-source.example/job", categories=["Employment"],
        )
        cls.pending = PracticeForm.objects.create(
            title="Pending form", status=FormStatus.AWAITING_REVIEW,
            source_url="https://private-source.example/pending", categories=[],
        )

    def client_for(self, user):
        client = APIClient()
        client.force_login(user)
        return client

    def favorite_url(self, form):
        return reverse("form-favorite", args=[form.pk])

    def test_learner_favorites_a_form_and_sees_it_listed(self):
        client = self.client_for(self.learner)
        response = client.put(self.favorite_url(self.form))
        self.assertEqual(response.status_code, 201)
        self.assertEqual(response.json(), {"formId": str(self.form.pk), "favorite": True})
        listed = client.get(reverse("favorite-list")).json()
        self.assertEqual([f["id"] for f in listed], [str(self.form.pk)])
        self.assertEqual(listed[0]["title"], "Housing application")

    def test_favoriting_twice_keeps_one_entry(self):
        client = self.client_for(self.learner)
        self.assertEqual(client.put(self.favorite_url(self.form)).status_code, 201)
        self.assertEqual(client.put(self.favorite_url(self.form)).status_code, 200)
        self.assertEqual(FavoriteForm.objects.filter(learner=self.learner, form=self.form).count(), 1)
        self.assertEqual(len(client.get(reverse("favorite-list")).json()), 1)

    def test_favorites_survive_signing_out_and_back_in(self):
        self.client_for(self.learner).put(self.favorite_url(self.form))
        fresh = self.client_for(self.learner)  # a new session for the same account
        self.assertEqual([f["id"] for f in fresh.get(reverse("favorite-list")).json()], [str(self.form.pk)])

    def test_one_learners_list_is_private_from_another(self):
        self.client_for(self.learner).put(self.favorite_url(self.form))
        other = self.client_for(self.other_learner)
        self.assertEqual(other.get(reverse("favorite-list")).json(), [])
        # Removing "the same" favourite as another learner leaves the first list untouched.
        self.assertEqual(other.delete(self.favorite_url(self.form)).status_code, 204)
        self.assertTrue(FavoriteForm.objects.filter(learner=self.learner, form=self.form).exists())

    def test_learner_removes_a_favorite(self):
        client = self.client_for(self.learner)
        client.put(self.favorite_url(self.form))
        client.put(self.favorite_url(self.second))
        self.assertEqual(client.delete(self.favorite_url(self.form)).status_code, 204)
        self.assertEqual([f["id"] for f in client.get(reverse("favorite-list")).json()], [str(self.second.pk)])
        # Removing again is harmless.
        self.assertEqual(client.delete(self.favorite_url(self.form)).status_code, 204)

    def test_unavailable_or_unknown_forms_cannot_be_favorited(self):
        client = self.client_for(self.learner)
        response = client.put(self.favorite_url(self.pending))
        self.assertEqual(response.status_code, 403)
        self.assertEqual(response.json()["error"], "FORM_NOT_APPROVED")
        self.assertEqual(client.put(reverse("form-favorite", args=[uuid.uuid4()])).status_code, 404)
        self.assertFalse(FavoriteForm.objects.exists())

    def test_a_favorite_whose_form_is_withdrawn_is_hidden(self):
        client = self.client_for(self.learner)
        client.put(self.favorite_url(self.form))
        PracticeForm.objects.filter(pk=self.form.pk).update(status=FormStatus.WITHDRAWN)
        self.assertEqual(client.get(reverse("favorite-list")).json(), [])

    def test_only_signed_in_learners_have_favorites(self):
        anonymous = APIClient()
        self.assertEqual(anonymous.get(reverse("favorite-list")).status_code, 401)
        self.assertEqual(anonymous.put(self.favorite_url(self.form)).status_code, 401)
        for user in (self.reviewer, self.instructor):
            client = self.client_for(user)
            self.assertEqual(client.get(reverse("favorite-list")).status_code, 403)
            self.assertEqual(client.put(self.favorite_url(self.form)).status_code, 403)
        self.assertFalse(FavoriteForm.objects.exists())
