from django.urls import path

from .views import FavoriteFormView, FavoriteListView, FormDetailView, FormListView, FormVersionsView

urlpatterns = [
    path("forms", FormListView.as_view(), name="form-list"),
    path("forms/<uuid:form_id>", FormDetailView.as_view(), name="form-detail"),
    path("forms/<uuid:form_id>/versions", FormVersionsView.as_view(), name="form-versions"),
    path("forms/<uuid:form_id>/favorite", FavoriteFormView.as_view(), name="form-favorite"),
    path("favorites", FavoriteListView.as_view(), name="favorite-list"),
]
