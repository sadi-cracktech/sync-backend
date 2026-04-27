from django.contrib import admin

# Register your models here.

from .models import Annotation


@admin.register(Annotation)
class AnnotationAdmin(admin.ModelAdmin):
    list_display = (
        "id",
        "book_id",
        "type",
        "cfi",
        "text",
        "note",
        "color",
        "timestamp",
    )
    list_filter = ("type", "color")
    search_fields = ("book_id", "cfi", "text", "note")
