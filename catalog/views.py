from django.db import IntegrityError, transaction
from django.db.models import Prefetch
from rest_framework.exceptions import ValidationError
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from accounts.identity import LEARNER
from accounts.permissions import HasRole
from guidance.models import Hint, Translation
from reviewer.lineage import version_history
from reviewer.models import FormStatus, PracticeForm

from .models import FavoriteForm
from .serializers import CatalogFilterSerializer, FormDetailSerializer, FormSummarySerializer


class FormListView(APIView):
    permission_classes = [IsAuthenticated, HasRole]
    allowed_roles = (LEARNER,)

    def get(self, request):
        filters = CatalogFilterSerializer(data=request.query_params)
        filters.is_valid(raise_exception=True)
        forms = PracticeForm.objects.filter(status=FormStatus.APPROVED)
        if keyword := filters.validated_data.get("keyword"):
            forms = forms.filter(title__icontains=keyword)
        forms = forms.order_by("-created_at", "id")
        if wanted := {value.casefold() for value in filters.validated_data.get("category", [])}:
            # A form matches when it has any selected category, ignoring case as
            # the reviewer-side duplicate check does. SQLite has no JSON
            # containment lookup, so the approved rows are filtered here.
            forms = [form for form in forms if wanted & {c.casefold() for c in form.categories}]
        return Response(FormSummarySerializer(forms, many=True).data)


class FormDetailView(APIView):
    permission_classes = [IsAuthenticated, HasRole]
    allowed_roles = (LEARNER,)

    def get(self, request, form_id):
        if request.query_params:
            raise ValidationError({"filters": "Form detail does not support filters."})
        try:
            form = PracticeForm.objects.prefetch_related(
                Prefetch("fields__hints", queryset=Hint.objects.filter(approved=True)),
                Prefetch("fields__translations", queryset=Translation.objects.filter(approved=True)),
                "checklist_items",
            ).get(pk=form_id)
        except PracticeForm.DoesNotExist:
            return Response({"error": "FORM_NOT_FOUND"}, status=404)
        # A learner keeps access to versions they practised, read-only, after
        # the form was replaced or removed; everyone else is told it moved or went away.
        practised = form.status in (FormStatus.SUPERSEDED, FormStatus.WITHDRAWN) and form.attempts.filter(learner=request.user).exists()
        if form.status == FormStatus.SUPERSEDED and not practised:
            current = form.current_version()
            return Response({
                "error": "FORM_REPLACED",
                "message": "This form was updated to match the real form.",
                "replacedBy": current and str(current.id),
            }, status=410)
        if form.status == FormStatus.WITHDRAWN and not practised:
            return Response({"error": "FORM_REMOVED", "message": "A Form Reviewer removed this form."}, status=410)
        if form.status != FormStatus.APPROVED and not practised:
            return Response({
                "error": "FORM_NOT_APPROVED",
                "message": "This form is not available for practice yet.",
            }, status=403)
        return Response(FormDetailSerializer(form).data)


class FormVersionsView(APIView):
    """The published versions of a form, newest first, with what changed in each."""

    permission_classes = [IsAuthenticated, HasRole]
    allowed_roles = (LEARNER,)

    def get(self, request, form_id):
        try:
            form = PracticeForm.objects.get(pk=form_id)
        except PracticeForm.DoesNotExist:
            return Response({"error": "FORM_NOT_FOUND"}, status=404)
        visible = form.status in (FormStatus.APPROVED, FormStatus.SUPERSEDED) or (
            form.status == FormStatus.WITHDRAWN and form.attempts.filter(learner=request.user).exists()
        )
        if not visible:
            return Response({"error": "FORM_NOT_APPROVED", "message": "This form is not available for practice."}, status=403)
        return Response(version_history(form))


class FavoriteListView(APIView):
    """US-21: the signed-in learner's own favourites, newest first.

    Only forms that are still available for practice are listed; a favourite
    whose form was later replaced or removed stays stored but is not shown.
    """

    permission_classes = [IsAuthenticated, HasRole]
    allowed_roles = (LEARNER,)

    def get(self, request):
        favorites = FavoriteForm.objects.filter(
            learner=request.user, form__status=FormStatus.APPROVED,
        ).select_related("form")
        return Response(FormSummarySerializer([f.form for f in favorites], many=True).data)


class FavoriteFormView(APIView):
    """US-21: add (PUT) or remove (DELETE) one form on the learner's favourites.

    Both calls are idempotent, so favouriting a form twice keeps one entry.
    """

    permission_classes = [IsAuthenticated, HasRole]
    allowed_roles = (LEARNER,)

    def put(self, request, form_id):
        try:
            form = PracticeForm.objects.get(pk=form_id)
        except PracticeForm.DoesNotExist:
            return Response({"error": "FORM_NOT_FOUND"}, status=404)
        if form.status != FormStatus.APPROVED:
            return Response({
                "error": "FORM_NOT_APPROVED",
                "message": "Only forms available for practice can be saved as favourites.",
            }, status=403)
        try:
            with transaction.atomic():
                _, created = FavoriteForm.objects.get_or_create(learner=request.user, form=form)
        except IntegrityError:
            created = False  # a concurrent request saved it first
        return Response({"formId": str(form.pk), "favorite": True}, status=201 if created else 200)

    def delete(self, request, form_id):
        FavoriteForm.objects.filter(learner=request.user, form_id=form_id).delete()
        return Response(status=204)
