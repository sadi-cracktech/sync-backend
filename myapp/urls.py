from django.urls import path
from .views import AnnotationSyncView

urlpatterns = [
    path("annotation/", AnnotationSyncView.as_view(), name="annotation-sync"),
]
