import logging
import time

from django.db import transaction
from django.db.models import Max
from rest_framework import status
from rest_framework.response import Response
from rest_framework.views import APIView

from .models import Annotation
from .serializers import AnnotationSerializer

logger = logging.getLogger(__name__)


class AnnotationSyncView(APIView):
    def get_latest_timestamp(self, book_id):
        """Return the highest timestamp in the database for this specific book."""
        if not book_id:
            return 0
        return (
            Annotation.objects.filter(book_id=book_id).aggregate(Max("timestamp"))[
                "timestamp__max"
            ]
            or 0
        )

    def get(self, request):
        book_id = request.query_params.get("book_id")

        # 1. Look for the optional timestamp parameter in the URL
        # e.g., /api/annotation/?book_id=my_book&timestamp=1713532800000
        client_timestamp = request.query_params.get("timestamp")

        if not book_id:
            return Response(
                {"error": "You must provide a ?book_id= parameter."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        # 2. Fetch the annotations for this book
        queryset = Annotation.objects.filter(book_id=book_id)

        # 3. If the user provided a timestamp, ONLY return items modified AT or AFTER that time
        if client_timestamp:
            try:
                # Convert string from URL to integer
                client_time_int = int(client_timestamp)
                queryset = queryset.filter(timestamp__gte=client_time_int)
            except ValueError:
                return Response(
                    {"error": "Timestamp must be a valid integer."},
                    status=status.HTTP_400_BAD_REQUEST,
                )

        serializer = AnnotationSerializer(queryset, many=True)

        logger.debug(
            "GET: book=%s, since=%s, returned=%d",
            book_id,
            client_timestamp or "all",
            len(serializer.data),
        )

        return Response(
            {"timestamp": self.get_latest_timestamp(book_id), "data": serializer.data}
        )

    @transaction.atomic
    def put(self, request):
        book_id = request.data.get("book_id")
        annotations_data = request.data.get("data")

        if not book_id or not isinstance(annotations_data, list):
            return Response(
                {"error": "Payload must include a 'book_id' string and a 'data' list."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        # --- DEDUPLICATE THE INCOMING PAYLOAD ---
        # If there are duplicate CFIs in the payload, keep the last one.
        unique_annotations_map = {}

        for item in annotations_data:
            if "cfi" not in item:
                return Response(
                    {"error": "Every item must include a 'cfi' to perform a sync."},
                    status=status.HTTP_400_BAD_REQUEST,
                )

            item["book_id"] = book_id
            cfi_string = str(item["cfi"])
            unique_annotations_map[cfi_string] = item

        # Fetch existing records by CFI in a single query
        existing_qs = Annotation.objects.filter(
            book_id=book_id, cfi__in=unique_annotations_map.keys()
        )
        existing_map = {str(obj.cfi): obj for obj in existing_qs}

        # Generate ONE timestamp for this entire batch of updates
        sync_timestamp = int(time.time() * 1000)

        # Separate into create vs. update lists for bulk operations
        to_create = []
        to_update = []
        update_fields = {"text", "note", "type", "color"}

        for item_cfi, item in unique_annotations_map.items():
            if item_cfi in existing_map:
                # CFI exists -> UPDATE
                instance = existing_map[item_cfi]
                for field in update_fields:
                    if field in item:
                        setattr(instance, field, item[field])
                instance.timestamp = sync_timestamp
                to_update.append(instance)
            else:
                # CFI does not exist -> CREATE
                to_create.append(
                    Annotation(
                        book_id=book_id,
                        cfi=item_cfi,
                        text=item.get("text", ""),
                        note=item.get("note"),
                        type=item.get("type", "highlight"),
                        color=item.get("color", "yellow"),
                        timestamp=sync_timestamp,
                    )
                )

        if to_create:
            Annotation.objects.bulk_create(to_create)
        if to_update:
            Annotation.objects.bulk_update(
                to_update, list(update_fields | {"timestamp"})
            )

        logger.info(
            "SYNC: book=%s, created=%d, updated=%d",
            book_id,
            len(to_create),
            len(to_update),
        )

        # Fetch the completely updated list for this book
        all_annotations = Annotation.objects.filter(book_id=book_id)
        all_serializer = AnnotationSerializer(all_annotations, many=True)

        return Response(
            {"timestamp": sync_timestamp, "data": all_serializer.data},
            status=status.HTTP_200_OK,
        )
