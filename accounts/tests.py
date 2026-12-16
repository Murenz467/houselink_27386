from django.test import TestCase
from django.urls import reverse

from listings.models import Property

from .models import User


class AgentTests(TestCase):
    def setUp(self):
        self.a = User.objects.create_user("a1", "a1@x.rw", "pw12345!", role="OWNER", first_name="Aline", last_name="U",
                                          phone="0788123456", district="Gasabo", verified=True, agency_name="Uwase Properties")
        self.b = User.objects.create_user("a2", "a2@x.rw", "pw12345!", role="OWNER", first_name="Eric", last_name="M",
                                          phone="0722456789", district="Huye", verified=True)
        self.unverified = User.objects.create_user("a3", "a3@x.rw", "pw12345!", role="OWNER", first_name="Zed",
                                                   phone="0788000111", verified=False)
        self.cust = User.objects.create_user("c1", "c1@x.rw", "pw12345!", role="CUSTOMER")
        self.prop = Property.objects.create(owner=self.a, title="Nice house", description="d", district="Gasabo",
                                            address="x", price=1000, status="PUBLISHED")

    # ---- access rules ----
    def test_visitors_cannot_see_agents(self):
        for url in (reverse("accounts:agents"), reverse("accounts:agent_detail", args=[self.a.pk])):
            r = self.client.get(url)
            self.assertEqual(r.status_code, 302); self.assertIn("/accounts/login/", r["Location"])

    def test_visitor_property_page_hides_agent_contact(self):
        r = self.client.get(self.prop.get_absolute_url())
        self.assertNotContains(r, "tel:+250788123456"); self.assertNotContains(r, "wa.me")
        self.assertNotContains(r, "0788123456"); self.assertContains(r, "Agent contact is for members")

    def test_visitor_home_has_no_agent_cards_but_login_prompt(self):
        r = self.client.get(reverse("listings:list"))
        self.assertNotContains(r, "agent-card"); self.assertContains(r, "Log in or create a free account")
        self.assertNotContains(r, reverse("accounts:agents"))  # no nav/footer link

    def test_customer_and_owner_can_view_agents(self):
        for user in (self.cust, self.b):
            self.client.force_login(user)
            self.assertEqual(self.client.get(reverse("accounts:agents")).status_code, 200)
            self.assertEqual(self.client.get(reverse("accounts:agent_detail", args=[self.a.pk])).status_code, 200)

    def test_member_sees_contact_on_property_page(self):
        self.client.force_login(self.cust)
        r = self.client.get(self.prop.get_absolute_url())
        self.assertContains(r, "tel:+250788123456"); self.assertContains(r, "wa.me/250788123456")

    # ---- browsing ----
    def test_phone_helpers(self):
        self.assertEqual(self.a.phone_intl, "+250788123456")
        self.assertEqual(self.a.whatsapp_url, "https://wa.me/250788123456")
        self.assertEqual(self.a.initials, "AU")

    def test_directory_lists_only_verified_with_call_links(self):
        self.client.force_login(self.cust)
        r = self.client.get(reverse("accounts:agents"))
        self.assertContains(r, "tel:+250788123456"); self.assertContains(r, "Uwase Properties")
        self.assertNotContains(r, "Zed")

    def test_browse_by_area(self):
        self.client.force_login(self.cust)
        r = self.client.get(reverse("accounts:agents"), {"district": "Huye"})
        self.assertContains(r, "Eric"); self.assertNotContains(r, "Aline")
        self.assertEqual({a["district"] for a in r.context["areas"]}, {"Gasabo", "Huye"})  # chips list areas

    def test_sort_and_search(self):
        self.client.force_login(self.cust)
        r = self.client.get(reverse("accounts:agents"), {"sort": "listings"})
        self.assertEqual(list(r.context["page"])[0], self.a)  # has a published listing
        r = self.client.get(reverse("accounts:agents"), {"q": "uwase"})
        self.assertEqual(list(r.context["page"]), [self.a])
        self.assertEqual(self.client.get(reverse("accounts:agents"), {"sort": "bogus"}).status_code, 200)

    def test_agent_profile_shows_listings(self):
        self.client.force_login(self.cust)
        r = self.client.get(reverse("accounts:agent_detail", args=[self.a.pk]))
        self.assertContains(r, "Nice house"); self.assertContains(r, "tel:+250788123456")

    def test_home_suggests_agents_in_searched_district_for_members(self):
        self.client.force_login(self.cust)
        r = self.client.get(reverse("listings:list"), {"district": "Huye"})
        self.assertContains(r, "find what you're looking for?")
        self.assertEqual(r.context["featured_agents"][0], self.b)

    def test_owner_sees_own_profile_page(self):
        self.client.force_login(self.a)
        self.assertEqual(self.client.get(reverse("accounts:profile")).status_code, 200)

    def test_owner_must_give_phone_to_register(self):
        data = {"username": "newo", "first_name": "N", "last_name": "O", "email": "n@x.rw", "role": "OWNER",
                "password1": "Str0ngPass!9", "password2": "Str0ngPass!9"}
        r = self.client.post(reverse("accounts:register"), data)
        self.assertEqual(r.status_code, 200); self.assertFalse(User.objects.filter(username="newo").exists())
        data["phone"] = "0788999888"
        self.client.post(reverse("accounts:register"), data)
        self.assertTrue(User.objects.filter(username="newo").exists())
