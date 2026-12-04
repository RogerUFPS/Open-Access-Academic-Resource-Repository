from copy import deepcopy

from rest_framework.test import APITestCase
from django.utils import timezone

from apps.account.models import User
from apps.agent.models import RagExample, RagRevision
from apps.journal.models import Journal
from .test_rag import CONTENT


class RagAdminTests(APITestCase):
    @classmethod
    def setUpTestData(cls):
        cls.proposer = User.objects.create_user(email="rag-api-proposer@example.com", permissions={
            "agent": {"rag-examples": {"view": True, "propose": True}},
        })
        cls.reviewer = User.objects.create_user(email="rag-api-reviewer@example.com", permissions={
            "agent": {"rag-examples": {"view": True, "approve": True}},
        })
        cls.reader = User.objects.create_user(email="rag-api-reader@example.com", permissions={
            "agent": {"rag-examples": {"view": True}},
        })

    root = "/api/agent/rag-examples/"

    def create(self, **changes):
        self.client.force_authenticate(self.proposer)
        response = self.client.post(self.root, dict(deepcopy(CONTENT), **changes), format="json")
        self.assertEqual(response.status_code, 201, response.data)
        return response.data

    def review(self, example, action="approve", revision_id=None, **changes):
        self.client.force_authenticate(self.reviewer)
        return self.client.post(f"{self.root}{example['id']}/{action}/", {
            "revision_id": revision_id or example["latest_revision_id"],
            "expected_latest_revision": example["latest_revision_id"],
            "expected_active_revision": example["active_revision_id"], "expected_status": example["status"],
            "reason": "Revisado por administración.", **changes,
        }, format="json")

    def test_anonymous_and_unrelated_users_cannot_read_or_write(self):
        self.assertEqual(self.client.get(self.root).status_code, 401)
        outsider = User.objects.create_user(email="rag-api-outsider@example.com")
        self.client.force_authenticate(outsider)
        self.assertEqual(self.client.get(self.root).status_code, 403)
        self.assertEqual(self.client.post(self.root, CONTENT, format="json").status_code, 403)

    def test_reader_can_read_but_cannot_propose_or_review(self):
        example = self.create()
        self.client.force_authenticate(self.reader)
        response = self.client.get(f"{self.root}{example['id']}/")
        self.assertEqual(response.status_code, 200)
        self.assertIn("no-store", response["Cache-Control"])
        self.assertEqual(self.client.post(self.root, CONTENT, format="json").status_code, 403)
        for action in ("approve", "confirm", "suspend", "retire"):
            self.assertEqual(self.client.post(f"{self.root}{example['id']}/{action}/", {}, format="json").status_code, 403)

    def test_proposer_cannot_approve_or_confirm(self):
        example = self.create()
        for action in ("approve", "confirm", "suspend", "retire"):
            response = self.client.post(f"{self.root}{example['id']}/{action}/", {}, format="json")
            self.assertEqual(response.status_code, 403, action)

    def test_reviewer_cannot_create_proposals(self):
        self.client.force_authenticate(self.reviewer)
        self.assertEqual(self.client.post(self.root, CONTENT, format="json").status_code, 403)

    def test_clients_cannot_set_audit_state_or_override_the_model(self):
        self.client.force_authenticate(self.proposer)
        for changes in ({"approved_by": self.proposer.pk}, {"status": "approved"}, {"review_status": "approved"},
                        {"vector": [1, 0]}, {"expected_response": "Texto sin contrato"}, {"context": []}):
            with self.subTest(changes=changes):
                response = self.client.post(self.root, dict(CONTENT, **changes), format="json")
                self.assertEqual(response.status_code, 400)
        self.assertEqual(RagExample.objects.count(), 0)

    def test_lists_search_status_and_pagination(self):
        first = self.create(user_message="Consulta ambigua de modelos")
        second = self.create(user_message="Segunda consulta")
        self.review(second)
        self.client.force_authenticate(self.reader)
        page = self.client.get(self.root, {"page_size": 1})
        self.assertEqual(page.data["total_items"], 2)
        self.assertEqual(page.data["total_pages"], 2)
        filtered = self.client.get(self.root, {"status": "draft", "search": "ambigua"})
        self.assertEqual([row["id"] for row in filtered.data["results"]], [first["id"]])
        self.assertEqual(self.client.get(self.root, {"status": "inventado"}).status_code, 400)

    def test_approval_records_actor_reason_and_history_without_vectors(self):
        example = self.create()
        response = self.review(example)
        self.assertEqual(response.status_code, 200, response.data)
        self.assertEqual(response.data["status"], "approved")
        revision = response.data["revisions"][0]
        self.assertEqual(revision["approved_by"], self.reviewer.email)
        self.assertNotIn("embeddings", revision)
        self.assertNotIn("vector", revision)
        history = self.client.get(f"{self.root}{example['id']}/history/")
        self.assertEqual(history.data["results"][0]["action"], "approved")
        self.assertEqual(history.data["results"][0]["reason"], "Revisado por administración.")

    def test_proposal_keeps_previous_approval_and_old_content(self):
        example = self.review(self.create()).data
        self.client.force_authenticate(self.proposer)
        response = self.client.post(f"{self.root}{example['id']}/revisions/", {
            **CONTENT, "guidance": "Guía corregida", "expected_latest_revision": example["latest_revision_id"],
        }, format="json")
        self.assertEqual(response.status_code, 201, response.data)
        self.assertEqual(response.data["active_revision_id"], example["active_revision_id"])
        self.assertEqual(response.data["latest_revision_number"], 2)
        old = RagRevision.objects.get(pk=example["active_revision_id"])
        self.assertEqual(old.guidance, CONTENT["guidance"])
        versions = self.client.get(f"{self.root}{example['id']}/revisions/", {"page_size": 1})
        self.assertEqual(versions.data["total_items"], 2)

    def test_stale_proposal_or_review_returns_conflict(self):
        stale = self.create()
        fresh = self.review(stale).data
        self.assertEqual(self.review(stale, "retire").status_code, 409)
        self.client.force_authenticate(self.proposer)
        payload = {**CONTENT, "expected_latest_revision": fresh["latest_revision_id"]}
        self.assertEqual(self.client.post(f"{self.root}{fresh['id']}/revisions/", payload, format="json").status_code, 201)
        self.assertEqual(self.client.post(f"{self.root}{fresh['id']}/revisions/", payload, format="json").status_code, 409)

    def test_revision_must_belong_to_the_example(self):
        first = self.create()
        second = self.create()
        self.assertEqual(self.review(first, revision_id=second["latest_revision_id"]).status_code, 404)

    def test_suspend_confirm_and_retire_require_reason_and_keep_versions(self):
        approved = self.review(self.create()).data
        self.assertEqual(self.review(approved, "suspend", reason="").status_code, 400)
        suspended = self.review(approved, "suspend").data
        self.assertEqual(suspended["status"], "suspended")
        confirmed = self.review(suspended, "confirm", revision_id=suspended["active_revision_id"])
        self.assertEqual(confirmed.status_code, 200, confirmed.data)
        self.assertEqual(confirmed.data["latest_revision_number"], 2)
        self.assertEqual(confirmed.data["status"], "approved")
        retired = self.review(confirmed.data, "retire").data
        self.assertEqual(retired["status"], "retired")
        self.assertEqual(self.review(retired, "confirm").status_code, 400)

    def test_unpublished_dependencies_block_approval_and_are_explained_in_detail(self):
        journal = Journal.objects.create(issn="9999-0007", title="Revista administrativa", created_by=self.proposer)
        example = self.create(scope="catalog", dependencies=[{"kind": "journal", "object_id": journal.pk}])
        self.assertTrue(example["revisions"][0]["validation_errors"])
        self.assertEqual(self.review(example).status_code, 400)
        Journal.objects.filter(pk=journal.pk).update(active=True, validated_at=timezone.now())
        self.assertEqual(self.review(example).status_code, 200)

    def test_catalog_options_search_does_not_expose_secrets(self):
        journal = Journal.objects.create(issn="9999-0008", title="Opciones administrativas", created_by=self.proposer)
        self.client.force_authenticate(self.reader)
        response = self.client.get(self.root + "dependency-options/", {"kind": "journal", "search": journal.issn})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["results"][0]["object_id"], journal.pk)
        self.assertEqual(response.data["results"][0]["publication_status"], "pendiente")
        self.assertEqual(self.client.get(self.root + "dependency-options/", {"kind": "account.User"}).status_code, 400)

    def test_no_direct_update_or_delete_of_reviewed_content(self):
        example = self.create()
        self.client.force_authenticate(self.reviewer)
        url = f"{self.root}{example['id']}/"
        self.assertIn(self.client.patch(url, {"guidance": "Sobrescribir"}, format="json").status_code, (403, 405))
        self.assertIn(self.client.delete(url).status_code, (403, 405))
