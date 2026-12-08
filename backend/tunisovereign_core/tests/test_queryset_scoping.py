"""Database-independent tests for role-scoped REST viewset querysets."""

import os
import sys
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import ANY, Mock, patch

BACKEND_ROOT = Path(__file__).resolve().parents[2]
REPOSITORY_ROOT = BACKEND_ROOT.parent
sys.path.insert(0, str(REPOSITORY_ROOT))
sys.path.insert(0, str(BACKEND_ROOT))
os.environ.setdefault("DJANGO_SETTINGS_MODULE", "tunisovereign_config.settings")
os.environ.setdefault("DJANGO_SECRET_KEY", "ci-test-secret-key-not-for-production")

import django

django.setup()

from tunisovereign_core.api_rest import (
    AnomalyAndForecastEventViewSet,
    CooperativeUnitViewSet,
    OnChainZKReceiptViewSet,
    TelemetryReadingViewSet,
)


def make_view(viewset_class, role, governorate="Kasserine"):
    view = viewset_class()
    view.request = SimpleNamespace(
        user=SimpleNamespace(role=role, governorate=governorate)
    )
    return view


class CooperativeQuerysetScopingTests(unittest.TestCase):
    @patch("tunisovereign_core.api_rest.CooperativeUnit.objects")
    def test_national_admin_receives_all_cooperatives(self, manager):
        expected = object()
        manager.all.return_value = expected

        result = make_view(CooperativeUnitViewSet, "NATIONAL_ADMIN").get_queryset()

        self.assertIs(result, expected)
        manager.all.assert_called_once_with()

    @patch("tunisovereign_core.api_rest.CooperativeUnit.objects")
    def test_member_receives_only_active_membership_cooperatives(self, manager):
        expected = object()
        manager.filter.return_value.distinct.return_value = expected

        view = make_view(CooperativeUnitViewSet, "COOP_MEMBER")
        result = view.get_queryset()

        self.assertIs(result, expected)
        manager.filter.assert_called_once_with(
            memberships__user=view.request.user,
            memberships__is_active=True,
        )
        manager.filter.return_value.distinct.assert_called_once_with()

    @patch("tunisovereign_core.api_rest.CooperativeUnit.objects")
    def test_regional_auditor_receives_only_own_governorate(self, manager):
        expected = object()
        manager.filter.return_value = expected

        result = make_view(
            CooperativeUnitViewSet, "REGIONAL_AUDITOR", "Gafsa"
        ).get_queryset()

        self.assertIs(result, expected)
        manager.filter.assert_called_once_with(governorate="Gafsa")

    @patch("tunisovereign_core.api_rest.CooperativeUnit.objects")
    def test_unknown_role_receives_no_cooperatives(self, manager):
        expected = object()
        manager.none.return_value = expected

        result = make_view(CooperativeUnitViewSet, "AGENT_SERVICE").get_queryset()

        self.assertIs(result, expected)
        manager.none.assert_called_once_with()


class RelatedResourceQuerysetScopingTests(unittest.TestCase):
    def _assert_scoped_queryset(self, model_path, viewset_class, role, expected_filter):
        with patch(model_path) as manager:
            base_queryset = manager.select_related.return_value
            expected = object()
            view = make_view(viewset_class, role, "Sfax")
            if role == "COOP_MEMBER":
                filtered_queryset = Mock()
                filtered_queryset.distinct.return_value = expected
                base_queryset.filter.return_value = filtered_queryset
            else:
                base_queryset.filter.return_value = expected

            result = view.get_queryset()

            self.assertIs(result, expected)
            manager.select_related.assert_called_once()
            base_queryset.filter.assert_called_once_with(
                **{
                    key: view.request.user if value is ANY else value
                    for key, value in expected_filter.items()
                }
            )
            if role == "COOP_MEMBER":
                filtered_queryset.distinct.assert_called_once_with()

    def test_member_telemetry_is_limited_to_active_membership(self):
        self._assert_scoped_queryset(
            "tunisovereign_core.api_rest.TelemetryReading.objects",
            TelemetryReadingViewSet,
            "COOP_MEMBER",
            {
                "node__coop__memberships__user": ANY,
                "node__coop__memberships__is_active": True,
            },
        )

    def test_regional_auditor_telemetry_is_governorate_scoped(self):
        self._assert_scoped_queryset(
            "tunisovereign_core.api_rest.TelemetryReading.objects",
            TelemetryReadingViewSet,
            "REGIONAL_AUDITOR",
            {"node__coop__governorate": "Sfax"},
        )

    def test_regional_auditor_anomalies_are_governorate_scoped(self):
        self._assert_scoped_queryset(
            "tunisovereign_core.api_rest.AnomalyAndForecastEvent.objects",
            AnomalyAndForecastEventViewSet,
            "REGIONAL_AUDITOR",
            {"node__coop__governorate": "Sfax"},
        )

    def test_member_receipts_are_limited_to_active_membership(self):
        self._assert_scoped_queryset(
            "tunisovereign_core.api_rest.OnChainZKReceipt.objects",
            OnChainZKReceiptViewSet,
            "COOP_MEMBER",
            {
                "agent_execution__coop__memberships__user": ANY,
                "agent_execution__coop__memberships__is_active": True,
            },
        )


if __name__ == "__main__":
    unittest.main()
