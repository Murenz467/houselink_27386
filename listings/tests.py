import shutil
import tempfile
from decimal import Decimal

from django.core.management import call_command
from django.test import TestCase, override_settings
from django.urls import reverse

from accounts.models import User
from listings.models import InvalidTransition, Property

S = Property.Status


def make_owner(username="owner", verified=True):
    return User.objects.create_user(username=username, email=f"{username}@x.rw", password="pass12345",
                                    role="OWNER", phone="0788123456", verified=verified)


def make_prop(owner, **kw):
    data = dict(owner=owner, title="Test house", description="Nice", district="Gasabo", address="Kimironko",
                bedrooms=3, bathrooms=2, area_sqm=120, price=Decimal("400000"), status=S.PUBLISHED)
    data.update(kw)
    return Property.objects.create(**data)


class PropertyModelTests(TestCase):
    def setUp(self):
        self.owner = make_owner()

    def test_amenity_list_and_price_per_sqm(self):
        p = make_prop(self.owner, amenities="Garden, Water tank , ,Parking", listing_type="SALE", price=Decimal("120000000"))
        self.assertEqual(p.amenity_list, ["Garden", "Water tank", "Parking"])
        self.assertEqual(p.price_per_sqm, 1000000)

    def test_price_per_sqm_none_without_area(self):
        self.assertIsNone(make_prop(self.owner, area_sqm=None).price_per_sqm)

    def test_invalid_transition_rejected(self):
        p = make_prop(self.owner, status=S.DRAFT)
        with self.assertRaises(InvalidTransition):
            p.transition(S.PUBLISHED)


class ListingViewTests(TestCase):
    def setUp(self):
        self.owner = make_owner()
        self.cheap = make_prop(self.owner, title="Cheap room", property_type="ROOM", price=Decimal("60000"), furnished=False)
        self.pricey = make_prop(self.owner, title="Pricey villa", price=Decimal("900000"), furnished=True, is_featured=True)
        self.draft = make_prop(self.owner, title="Hidden draft", status=S.DRAFT)

    def titles(self, response):
        return [p.title for p in response.context["page"]]

    def test_home_shows_only_published_and_featured(self):
        r = self.client.get(reverse("listings:list"))
        self.assertEqual(r.status_code, 200)
        self.assertNotIn("Hidden draft", self.titles(r))
        self.assertEqual([p.title for p in r.context["featured"]], ["Pricey villa"])
        self.assertEqual(r.context["stats"]["listings"], 2)

    def test_sorting_and_filters(self):
        asc = self.client.get(reverse("listings:list"), {"sort": "price_asc"})
        self.assertEqual(self.titles(asc), ["Cheap room", "Pricey villa"])
        desc = self.client.get(reverse("listings:list"), {"sort": "price_desc"})
        self.assertEqual(self.titles(desc), ["Pricey villa", "Cheap room"])
        furnished = self.client.get(reverse("listings:list"), {"furnished": "on"})
        self.assertEqual(self.titles(furnished), ["Pricey villa"])
        rooms = self.client.get(reverse("listings:list"), {"property_type": "ROOM"})
        self.assertEqual(self.titles(rooms), ["Cheap room"])

    def test_detail_counts_views_but_not_for_owner(self):
        url = self.pricey.get_absolute_url()
        self.client.get(url)
        self.client.get(url)
        self.pricey.refresh_from_db()
        self.assertEqual(self.pricey.view_count, 2)
        self.client.login(username="owner", password="pass12345")
        self.client.get(url)
        self.pricey.refresh_from_db()
        self.assertEqual(self.pricey.view_count, 2)

    def test_draft_is_hidden_from_public(self):
        self.assertEqual(self.client.get(self.draft.get_absolute_url()).status_code, 404)

    def test_owner_can_create_with_new_fields(self):
        self.client.login(username="owner", password="pass12345")
        r = self.client.post(reverse("listings:create"), {
            "title": "New listing", "listing_type": "RENT", "property_type": "APARTMENT", "district": "Kicukiro",
            "address": "Gikondo", "bedrooms": 2, "bathrooms": 2, "area_sqm": 90, "furnished": "on",
            "amenities": "Lift, Wi-Fi", "price": 350000, "description": "Great", "submit_now": "1"})
        self.assertEqual(r.status_code, 302)
        p = Property.objects.get(title="New listing")
        self.assertEqual((p.status, p.bathrooms, p.furnished, p.parking), (S.PENDING, 2, True, False))

    def test_custom_error_pages(self):
        self.assertEqual(self.client.get("/definitely-not-a-page/").status_code, 404)


_MEDIA = tempfile.mkdtemp(prefix="houselink-test-media-")


@override_settings(MEDIA_ROOT=_MEDIA)
class SeedDemoTests(TestCase):
    @classmethod
    def tearDownClass(cls):
        super().tearDownClass()
        shutil.rmtree(_MEDIA, ignore_errors=True)

    def test_seed_is_idempotent_and_consistent(self):
        call_command("seed_demo", verbosity=0)
        first = Property.objects.count()
        self.assertGreaterEqual(first, 30)
        call_command("seed_demo", verbosity=0)
        self.assertEqual(Property.objects.count(), first)
        # Every public listing has photos, a real description, and a verified owner.
        for p in Property.objects.filter(status=S.PUBLISHED):
            self.assertTrue(p.photos.exists(), p.title)
            self.assertGreater(len(p.description), 80, p.title)
            self.assertTrue(p.owner.verified, p.title)
        # Reserved / closed listings are backed by a paid or completed booking.
        for p in Property.objects.filter(status=S.RESERVED):
            self.assertTrue(p.bookings.filter(status="PAID").exists(), p.title)
        for p in Property.objects.filter(status=S.CLOSED):
            self.assertTrue(p.bookings.filter(status="COMPLETED").exists(), p.title)

    def test_every_page_renders_for_each_role(self):
        call_command("seed_demo", verbosity=0)
        urls = ["listings:list", "listings:mine", "listings:favorites", "listings:verify",
                "bookings:mine", "bookings:requests", "chat:inbox", "accounts:agents", "accounts:profile"]
        for username in ("owner1", "customer1", "admin"):
            self.client.login(username=username, password="pass12345")
            for name in urls:
                code = self.client.get(reverse(name)).status_code
                self.assertIn(code, (200, 403), f"{username} {name} -> {code}")
            for p in Property.objects.filter(status__in=["PUBLISHED", "RESERVED", "CLOSED"])[:12]:
                self.assertEqual(self.client.get(p.get_absolute_url()).status_code, 200, p.title)
            self.client.logout()
