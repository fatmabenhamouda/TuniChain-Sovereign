"""Contributors: Feki Aya (3BIS2); Ben Hamouda Fatma (3BIS2); Kebayer Takwa (3BIS2); Almia Nour (3BIS1); Tasnim Hsan (3BIS1)"""

import os
import sys
import unittest
from pathlib import Path
from types import SimpleNamespace

BACKEND_ROOT = Path(__file__).resolve().parents[2]
REPOSITORY_ROOT = BACKEND_ROOT.parent
sys.path.insert(0, str(REPOSITORY_ROOT))
sys.path.insert(0, str(BACKEND_ROOT))
os.environ.setdefault("DJANGO_SETTINGS_MODULE", "tunisovereign_config.settings")
os.environ.setdefault("DJANGO_SECRET_KEY", "ci-test-secret-key-not-for-production")

import django

django.setup()

from tunisovereign_core.api_rest import (
    CooperativeUnitPermission,
    IsNationalAdmin,
    IsRegionalAuditor,
    TelemetryReadingPermission,
    ZKReceiptPermission,
)


def make_user(role, authenticated=True, governorate="Kasserine"):
    return SimpleNamespace(
        is_authenticated=authenticated,
        role=role,
        governorate=governorate,
    )


def make_request(user, method="GET"):
    return SimpleNamespace(user=user, method=method)


class MembershipQuery:
    def __init__(self, active):
        self.active = active
        self.filters = None

    def filter(self, **kwargs):
        self.filters = kwargs
        return self

    def exists(self):
        return self.active


class CooperativePermissionTests(unittest.TestCase):
    def setUp(self):
        self.permission = CooperativeUnitPermission()
        self.view = SimpleNamespace()

    def test_national_admin_can_read_and_write(self):
        request = make_request(make_user("NATIONAL_ADMIN"), "POST")
        self.assertTrue(self.permission.has_permission(request, self.view))

    def test_regional_auditor_can_read_but_cannot_write(self):
        user = make_user("REGIONAL_AUDITOR")
        self.assertTrue(
            self.permission.has_permission(make_request(user, "GET"), self.view)
        )
        self.assertFalse(
            self.permission.has_permission(make_request(user, "POST"), self.view)
        )

    def test_regional_auditor_is_limited_to_own_governorate(self):
        user = make_user("REGIONAL_AUDITOR", governorate="Gafsa")
        own_coop = SimpleNamespace(governorate="Gafsa")
        other_coop = SimpleNamespace(governorate="Kasserine")

        self.assertTrue(
            self.permission.has_object_permission(
                make_request(user), self.view, own_coop
            )
        )
        self.assertFalse(
            self.permission.has_object_permission(
                make_request(user), self.view, other_coop
            )
        )

    def test_coop_member_must_have_active_membership(self):
        user = make_user("COOP_MEMBER")
        active_coop = SimpleNamespace(
            memberships=MembershipQuery(active=True)
        )
        inactive_coop = SimpleNamespace(
            memberships=MembershipQuery(active=False)
        )

        self.assertTrue(
            self.permission.has_object_permission(
                make_request(user), self.view, active_coop
            )
        )
        self.assertFalse(
            self.permission.has_object_permission(
                make_request(user), self.view, inactive_coop
            )
        )
        self.assertEqual(
            active_coop.memberships.filters,
            {"user": user, "is_active": True},
        )
        self.assertEqual(
            inactive_coop.memberships.filters,
            {"user": user, "is_active": True},
        )

    def test_national_admin_can_access_any_cooperative_object(self):
        user = make_user("NATIONAL_ADMIN")
        coop_without_membership = SimpleNamespace(governorate="Tataouine")
        self.assertTrue(
            self.permission.has_object_permission(
                make_request(user), self.view, coop_without_membership
            )
        )

    def test_anonymous_and_agent_service_are_denied(self):
        for user in (
            make_user("COOP_MEMBER", authenticated=False),
            make_user("AGENT_SERVICE"),
        ):
            self.assertFalse(
                self.permission.has_permission(make_request(user), self.view)
            )


class ReadOnlyRolePermissionTests(unittest.TestCase):
    def setUp(self):
        self.view = SimpleNamespace()

    def test_regional_auditor_permission_allows_safe_methods_only(self):
        permission = IsRegionalAuditor()
        auditor = make_user("REGIONAL_AUDITOR")
        self.assertTrue(permission.has_permission(make_request(auditor), self.view))
        self.assertFalse(
            permission.has_permission(make_request(auditor, "POST"), self.view)
        )
        self.assertFalse(
            permission.has_permission(
                make_request(make_user("COOP_MEMBER")), self.view
            )
        )

    def test_national_admin_permission_requires_national_role(self):
        permission = IsNationalAdmin()
        self.assertTrue(
            permission.has_permission(
                make_request(make_user("NATIONAL_ADMIN")), self.view
            )
        )
        self.assertFalse(
            permission.has_permission(
                make_request(make_user("REGIONAL_AUDITOR")), self.view
            )
        )

    def test_telemetry_permission_is_read_only_for_human_roles(self):
        permission = TelemetryReadingPermission()
        for role in ("COOP_MEMBER", "REGIONAL_AUDITOR", "NATIONAL_ADMIN"):
            user = make_user(role)
            self.assertTrue(
                permission.has_permission(make_request(user, "GET"), self.view)
            )
            self.assertFalse(
                permission.has_permission(make_request(user, "POST"), self.view)
            )
        self.assertFalse(
            permission.has_permission(
                make_request(make_user("AGENT_SERVICE")), self.view
            )
        )

    def test_receipt_permission_is_read_only_and_excludes_agent_service(self):
        permission = ZKReceiptPermission()
        for role in ("COOP_MEMBER", "REGIONAL_AUDITOR", "NATIONAL_ADMIN"):
            user = make_user(role)
            self.assertTrue(
                permission.has_permission(make_request(user, "GET"), self.view)
            )
            self.assertFalse(
                permission.has_permission(make_request(user, "DELETE"), self.view)
            )
        self.assertFalse(
            permission.has_permission(
                make_request(make_user("AGENT_SERVICE")), self.view
            )
        )


if __name__ == "__main__":
    unittest.main()
