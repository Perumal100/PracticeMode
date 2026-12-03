from rest_framework import serializers

from attempts.timing import time_estimate
from guidance.serializers import ChecklistItemSerializer, HintSerializer, TranslationSerializer, guidance_languages
from reviewer.lineage import version_number
from reviewer.models import FormField, PracticeForm


MAX_CATEGORY_FILTERS = 10


class CatalogFilterSerializer(serializers.Serializer):
    keyword = serializers.CharField(required=False, max_length=200)
    # Repeatable: ?category=Housing&category=Education (US-02 AC-02).
    category = serializers.ListField(
        child=serializers.CharField(max_length=100), required=False, max_length=MAX_CATEGORY_FILTERS,
    )

    def validate(self, attrs):
        if set(self.initial_data) - set(self.fields):
            raise serializers.ValidationError({"filters": "Only the keyword and category filters are supported."})
        if len(self.initial_data.getlist("keyword")) > 1:
            raise serializers.ValidationError({"keyword": "Supply the keyword filter only once."})
        # DRF treats an optional empty QueryDict value as omitted. An explicitly
        # supplied empty filter is invalid, rather than an unfiltered request.
        if "keyword" in self.initial_data and not self.initial_data["keyword"].strip():
            raise serializers.ValidationError({"keyword": "The keyword filter cannot be blank."})
        if any(not value.strip() for value in self.initial_data.getlist("category")):
            raise serializers.ValidationError({"category": "A category filter cannot be blank."})
        return attrs


class FormSummarySerializer(serializers.ModelSerializer):
    class Meta:
        model = PracticeForm
        fields = ("id", "title", "status", "categories")


class FormFieldSerializer(serializers.ModelSerializer):
    hints = HintSerializer(many=True, read_only=True)
    translations = TranslationSerializer(many=True, read_only=True)

    class Meta:
        model = FormField
        fields = ("id", "position", "label", "input_type", "required", "validation", "hints", "translations")


class FormDetailSerializer(FormSummarySerializer):
    fields = FormFieldSerializer(many=True, read_only=True)
    guidance_languages = serializers.SerializerMethodField()
    # US-18: an empty list means no checklist was defined; nothing is made up.
    checklist = ChecklistItemSerializer(source="checklist_items", many=True, read_only=True)

    version = serializers.SerializerMethodField()
    replaced_by = serializers.SerializerMethodField()
    # How long a question usually takes, for the learner's progress bar.
    time_estimate = serializers.SerializerMethodField()

    class Meta(FormSummarySerializer.Meta):
        fields = (*FormSummarySerializer.Meta.fields, "version", "replaced_by", "guidance_languages", "checklist", "time_estimate", "fields")

    def get_time_estimate(self, form):
        return time_estimate(form)

    def get_version(self, form):
        return version_number(form)

    def get_replaced_by(self, form):
        current = form.current_version()
        return str(current.pk) if current and current.pk != form.pk else None

    def get_guidance_languages(self, form):
        return guidance_languages()
