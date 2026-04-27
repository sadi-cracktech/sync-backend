from rest_framework import serializers
from .models import Annotation


class AnnotationSerializer(serializers.ModelSerializer):
    class Meta:
        model = Annotation
        fields = ["book_id", "cfi", "text", "note", "type", "color", "timestamp"]
