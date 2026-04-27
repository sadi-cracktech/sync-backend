from django.db import models
import time


# Helper function to generate millisecond timestamps
def get_current_timestamp():
    return int(time.time() * 1000)


class Annotation(models.Model):
    TYPE_CHOICES = (
        ("highlight", "Highlight"),
        ("note", "Note"),
        ("bookmark", "Bookmark"),
        ("deleted", "Deleted"),
    )

    COLOR_CHOICES = (
        ("yellow", "Yellow"),
        ("green", "Green"),
        ("blue", "Blue"),
        ("pink", "Pink"),
        ("purple", "Purple"),
        ("none", "None"),
    )

    # Core identification (UUID is removed)
    book_id = models.CharField(max_length=255, db_index=True)
    cfi = models.CharField(max_length=255, db_index=True)

    # Data fields
    text = models.TextField()
    note = models.TextField(null=True, blank=True)
    type = models.CharField(max_length=20, choices=TYPE_CHOICES, default="highlight")
    color = models.CharField(max_length=50, choices=COLOR_CHOICES, default="yellow")

    # Versioning Field
    # Every time a row is created or updated, it gets stamped with the sync time
    timestamp = models.BigIntegerField(db_index=True, default=get_current_timestamp)

    class Meta:
        # A specific CFI inside a specific Book can only exist once.
        # This replaces the need for a UUID!
        unique_together = ("book_id", "cfi")
        ordering = ["-timestamp"]

    def __str__(self):
        return f"{self.type.title()} - {self.book_id} - {self.cfi} (t:{self.timestamp})"
