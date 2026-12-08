"""Request-level validation tests for the Darja REST webhook."""

import os
import sys
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

BACKEND_ROOT = Path(__file__).resolve().parents[2]
REPOSITORY_ROOT = BACKEND_ROOT.parent
sys.path.insert(0, str(REPOSITORY_ROOT))
sys.path.insert(0, str(BACKEND_ROOT))
os.environ.setdefault("DJANGO_SETTINGS_MODULE", "tunisovereign_config.settings")
os.environ.setdefault("DJANGO_SECRET_KEY", "ci-test-secret-key-not-for-production")

import django

django.setup()

from django.test import RequestFactory
from rest_framework.test import force_authenticate

from tunisovereign_core.api_rest import darja_intent_webhook


class DarjaWebhookValidationTests(unittest.TestCase):
    def setUp(self):
        self.factory = RequestFactory()
        self.user = SimpleNamespace(
            pk=17,
            is_authenticated=True,
            role="NATIONAL_ADMIN",
            governorate="Kasserine",
        )

    def post(self, payload, user=None):
        request = self.factory.post(
            "/api/v1/darja-intent/",
            data=payload,
            content_type="application/json",
        )
        if user is not None:
            force_authenticate(request, user=user)
        return darja_intent_webhook(request)

    def test_unauthenticated_request_is_rejected(self):
        response = self.post({})

        self.assertEqual(response.status_code, 401)

    @patch("tunisovereign_core.api_rest.ResourceNodePlot.objects")
    def test_coop_member_without_active_membership_is_rejected(self, manager):
        memberships = SimpleNamespace(
            filter=lambda **kwargs: SimpleNamespace(exists=lambda: False)
        )
        node = SimpleNamespace(
            coop_id="coop-real",
            coop=SimpleNamespace(pk="coop-real", memberships=memberships),
        )
        manager.select_related.return_value.filter.return_value.first.return_value = node
        member = SimpleNamespace(
            pk=20,
            is_authenticated=True,
            role="COOP_MEMBER",
            governorate="Kasserine",
        )

        response = self.post({"node_code": "NODE-1"}, member)

        self.assertEqual(response.status_code, 403)
        self.assertIn("not an active member", response.data["detail"])

    @patch("tunisovereign_core.api_rest.transcribe_darja_audio")
    @patch("tunisovereign_core.api_rest.ResourceNodePlot.objects")
    def test_transcription_failure_returns_service_unavailable(self, manager, transcribe):
        node = SimpleNamespace(coop_id="coop-real", coop=SimpleNamespace(pk="coop-real"))
        manager.select_related.return_value.filter.return_value.first.return_value = node
        transcribe.side_effect = RuntimeError("transcription unavailable")

        response = self.post(
            {"node_code": "NODE-1", "audio_base64": "dmFsaWQ="},
            self.user,
        )

        self.assertEqual(response.status_code, 503)
        self.assertIn("transcription unavailable", response.data["detail"])

    @patch("tunisovereign_core.api_rest.ResourceNodePlot.objects")
    def test_unknown_node_is_rejected(self, manager):
        manager.select_related.return_value.filter.return_value.first.return_value = None

        response = self.post({}, self.user)

        self.assertEqual(response.status_code, 400)
        self.assertIn("registered telemetry node", response.data["detail"])

    @patch("tunisovereign_core.api_rest.ResourceNodePlot.objects")
    def test_cooperative_mismatch_is_rejected(self, manager):
        node = SimpleNamespace(coop_id="coop-real", coop=SimpleNamespace(pk="coop-real"))
        manager.select_related.return_value.filter.return_value.first.return_value = node

        response = self.post(
            {"node_code": "NODE-1", "cooperative_id": "coop-other"},
            self.user,
        )

        self.assertEqual(response.status_code, 400)
        self.assertIn("does not belong", response.data["detail"])

    @patch("tunisovereign_core.api_rest.ResourceNodePlot.objects")
    def test_regional_auditor_cannot_execute_settlement(self, manager):
        node = SimpleNamespace(coop_id="coop-real", coop=SimpleNamespace(pk="coop-real"))
        manager.select_related.return_value.filter.return_value.first.return_value = node
        auditor = SimpleNamespace(
            pk=18,
            is_authenticated=True,
            role="REGIONAL_AUDITOR",
            governorate="Kasserine",
        )

        response = self.post({"node_code": "NODE-1"}, auditor)

        self.assertEqual(response.status_code, 403)
        self.assertIn("cannot execute settlement", response.data["detail"])

    @patch("tunisovereign_core.api_rest.ResourceNodePlot.objects")
    def test_unknown_role_cannot_execute_settlement(self, manager):
        node = SimpleNamespace(coop_id="coop-real", coop=SimpleNamespace(pk="coop-real"))
        manager.select_related.return_value.filter.return_value.first.return_value = node
        user = SimpleNamespace(
            pk=19,
            is_authenticated=True,
            role="UNKNOWN_ROLE",
            governorate="Kasserine",
        )

        response = self.post({"node_code": "NODE-1"}, user)

        self.assertEqual(response.status_code, 403)
        self.assertIn("cannot execute", response.data["detail"])

    @patch("tunisovereign_core.api_rest.ResourceNodePlot.objects")
    def test_non_numeric_telemetry_is_rejected(self, manager):
        node = SimpleNamespace(coop_id="coop-real", coop=SimpleNamespace(pk="coop-real"))
        manager.select_related.return_value.filter.return_value.first.return_value = node

        response = self.post(
            {"node_code": "NODE-1", "moisture_pct": "not-a-number"},
            self.user,
        )

        self.assertEqual(response.status_code, 400)
        self.assertIn("must be numeric", response.data["detail"])

    @patch("tunisovereign_core.api_rest.ResourceNodePlot.objects")
    def test_out_of_range_or_non_finite_telemetry_is_rejected(self, manager):
        node = SimpleNamespace(coop_id="coop-real", coop=SimpleNamespace(pk="coop-real"))
        manager.select_related.return_value.filter.return_value.first.return_value = node

        for value in ("101", "-1", "nan", "inf"):
            with self.subTest(value=value):
                response = self.post(
                    {"node_code": "NODE-1", "moisture_pct": value},
                    self.user,
                )
                self.assertEqual(response.status_code, 400)
                self.assertIn("outside the supported range", response.data["detail"])

    @patch("tunisovereign_core.api_rest.ResourceNodePlot.objects")
    def test_invalid_audio_base64_is_rejected(self, manager):
        node = SimpleNamespace(coop_id="coop-real", coop=SimpleNamespace(pk="coop-real"))
        manager.select_related.return_value.filter.return_value.first.return_value = node

        response = self.post(
            {"node_code": "NODE-1", "audio_base64": "not base64!"},
            self.user,
        )

        self.assertEqual(response.status_code, 400)
        self.assertIn("valid base64", response.data["detail"])

    @patch("tunisovereign_core.api_rest.ResourceNodePlot.objects")
    def test_empty_transcript_is_rejected(self, manager):
        node = SimpleNamespace(coop_id="coop-real", coop=SimpleNamespace(pk="coop-real"))
        manager.select_related.return_value.filter.return_value.first.return_value = node

        response = self.post(
            {"node_code": "NODE-1", "darja_input": "   "},
            self.user,
        )

        self.assertEqual(response.status_code, 400)
        self.assertIn("non-empty transcript", response.data["detail"])


if __name__ == "__main__":
    unittest.main()
