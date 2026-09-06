"""A smoke test for the Django admin user form.

WHY IS THIS WORTH A TEST?
    The admin is how roles are assigned, so if its form fails to build, the whole
    demonstration is blocked before it starts. The profile fields added a new fieldset and
    made display_name read-only, and a typo in either would only surface when a human opened
    the page. This catches it in the suite instead.
"""

from django.contrib.auth import get_user_model
from django.test import TestCase

User = get_user_model()


class UserAdminTests(TestCase):
    def setUp(self):
        self.admin = User.objects.create_superuser(
            wallet_address="0x" + "cd" * 20, password="demo-admin-password"
        )
        self.client.force_login(self.admin)

    def test_the_user_list_page_loads(self):
        response = self.client.get("/admin/accounts/user/")
        self.assertEqual(response.status_code, 200)

    def test_the_user_edit_page_shows_the_profile_fields(self):
        holder = User.objects.create_user(
            wallet_address="0x" + "ab" * 20,
            role=User.Role.HOLDER,
            first_name="Sara",
            last_name="Ahmed",
        )

        response = self.client.get(f"/admin/accounts/user/{holder.id}/change/")

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "organization_type")
        self.assertContains(response, "profile_completed")

    def test_the_add_user_page_loads(self):
        response = self.client.get("/admin/accounts/user/add/")
        self.assertEqual(response.status_code, 200)
