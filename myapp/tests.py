import time

from django.test import TestCase
from rest_framework.test import APIClient

from .models import Annotation


class AnnotationSyncViewTests(TestCase):
    """Tests for GET and PUT on /api/annotation/"""

    def setUp(self):
        self.client = APIClient()
        self.book_id = "test-book-001"

        # Seed two annotations
        self.a1 = Annotation.objects.create(
            book_id=self.book_id,
            cfi="epubcfi(/6/4!/4/2/1:0)",
            text="First highlight",
            type="highlight",
            color="yellow",
            timestamp=1000,
        )
        self.a2 = Annotation.objects.create(
            book_id=self.book_id,
            cfi="epubcfi(/6/4!/4/2/2:0)",
            text="Second highlight",
            type="note",
            note="A note",
            color="blue",
            timestamp=2000,
        )

    # ─── GET Tests ────────────────────────────────────────────────

    def test_get_requires_book_id(self):
        resp = self.client.get("/api/annotation/")
        self.assertEqual(resp.status_code, 400)
        self.assertIn("error", resp.json())

    def test_get_returns_all_annotations_for_book(self):
        resp = self.client.get(f"/api/annotation/?book_id={self.book_id}")
        self.assertEqual(resp.status_code, 200)
        data = resp.json()
        self.assertEqual(len(data["data"]), 2)
        self.assertEqual(data["timestamp"], 2000)

    def test_get_with_timestamp_returns_delta(self):
        resp = self.client.get(
            f"/api/annotation/?book_id={self.book_id}&timestamp=2000"
        )
        self.assertEqual(resp.status_code, 200)
        data = resp.json()
        # Only a2 has timestamp >= 2000
        self.assertEqual(len(data["data"]), 1)
        self.assertEqual(data["data"][0]["cfi"], self.a2.cfi)

    def test_get_with_invalid_timestamp_returns_400(self):
        resp = self.client.get(
            f"/api/annotation/?book_id={self.book_id}&timestamp=not-a-number"
        )
        self.assertEqual(resp.status_code, 400)

    def test_get_unknown_book_returns_empty(self):
        resp = self.client.get("/api/annotation/?book_id=nonexistent-book")
        self.assertEqual(resp.status_code, 200)
        data = resp.json()
        self.assertEqual(len(data["data"]), 0)
        self.assertEqual(data["timestamp"], 0)

    # ─── PUT Tests ────────────────────────────────────────────────

    def test_put_requires_book_id_and_data(self):
        resp = self.client.put(
            "/api/annotation/", data={}, content_type="application/json"
        )
        self.assertEqual(resp.status_code, 400)

    def test_put_requires_cfi_in_items(self):
        resp = self.client.put(
            "/api/annotation/",
            data={"book_id": self.book_id, "data": [{"text": "no cfi"}]},
            content_type="application/json",
        )
        self.assertEqual(resp.status_code, 400)

    def test_put_creates_new_annotation(self):
        new_cfi = "epubcfi(/6/4!/4/2/99:0)"
        resp = self.client.put(
            "/api/annotation/",
            data={
                "book_id": self.book_id,
                "data": [
                    {
                        "cfi": new_cfi,
                        "text": "Brand new",
                        "type": "highlight",
                        "color": "green",
                    }
                ],
            },
            content_type="application/json",
        )
        self.assertEqual(resp.status_code, 200)
        self.assertTrue(
            Annotation.objects.filter(book_id=self.book_id, cfi=new_cfi).exists()
        )
        # Response should include all 3 annotations for the book
        self.assertEqual(len(resp.json()["data"]), 3)

    def test_put_updates_existing_annotation(self):
        resp = self.client.put(
            "/api/annotation/",
            data={
                "book_id": self.book_id,
                "data": [
                    {
                        "cfi": self.a1.cfi,
                        "text": "Updated text",
                        "color": "pink",
                    }
                ],
            },
            content_type="application/json",
        )
        self.assertEqual(resp.status_code, 200)
        self.a1.refresh_from_db()
        self.assertEqual(self.a1.text, "Updated text")
        self.assertEqual(self.a1.color, "pink")

    def test_put_deduplicates_payload(self):
        """If the same CFI appears twice, only the last value is used."""
        new_cfi = "epubcfi(/6/4!/4/2/50:0)"
        resp = self.client.put(
            "/api/annotation/",
            data={
                "book_id": self.book_id,
                "data": [
                    {"cfi": new_cfi, "text": "first version", "color": "yellow"},
                    {"cfi": new_cfi, "text": "second version", "color": "green"},
                ],
            },
            content_type="application/json",
        )
        self.assertEqual(resp.status_code, 200)
        obj = Annotation.objects.get(book_id=self.book_id, cfi=new_cfi)
        self.assertEqual(obj.text, "second version")
        self.assertEqual(obj.color, "green")

    def test_put_mixed_create_and_update(self):
        """A single PUT can both create new items and update existing ones."""
        new_cfi = "epubcfi(/6/4!/4/2/77:0)"
        resp = self.client.put(
            "/api/annotation/",
            data={
                "book_id": self.book_id,
                "data": [
                    # Update existing
                    {"cfi": self.a1.cfi, "text": "updated a1"},
                    # Create new
                    {"cfi": new_cfi, "text": "brand new entry"},
                ],
            },
            content_type="application/json",
        )
        self.assertEqual(resp.status_code, 200)
        self.a1.refresh_from_db()
        self.assertEqual(self.a1.text, "updated a1")
        self.assertTrue(
            Annotation.objects.filter(book_id=self.book_id, cfi=new_cfi).exists()
        )

    def test_put_returns_sync_timestamp(self):
        before = int(time.time() * 1000)
        resp = self.client.put(
            "/api/annotation/",
            data={
                "book_id": self.book_id,
                "data": [{"cfi": self.a1.cfi, "text": "ts test"}],
            },
            content_type="application/json",
        )
        after = int(time.time() * 1000)
        ts = resp.json()["timestamp"]
        self.assertGreaterEqual(ts, before)
        self.assertLessEqual(ts, after)
