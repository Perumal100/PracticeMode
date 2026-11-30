import uuid

from django.conf import settings
from django.db import models


class FavoriteForm(models.Model):
    """A learner keeps a practice form on their favourites list (US-21)."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    learner = models.ForeignKey(settings.AUTH_USER_MODEL, related_name="favorite_forms", on_delete=models.CASCADE)
    form = models.ForeignKey("reviewer.PracticeForm", related_name="favorited_by", on_delete=models.CASCADE)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]
        # A form appears on a learner's list at most once, even if two
        # favourite requests arrive together.
        constraints = [models.UniqueConstraint(fields=["learner", "form"], name="unique_favorite_per_learner")]
