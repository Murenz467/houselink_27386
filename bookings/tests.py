from datetime import date, timedelta

from django.test import TestCase
from django.urls import reverse

from accounts.models import User
from listings.models import InvalidTransition, Property

from .models import Booking, Payment

S = Property.Status


class Base(TestCase):
    def setUp(self):
        self.owner = User.objects.create_user("own", "o@x.rw", "pw12345!", role="OWNER")
        self.cust = User.objects.create_user("cus", "c@x.rw", "pw12345!", role="CUSTOMER")
        self.admin = User.objects.create_user("adm", "a@x.rw", "pw12345!", role="ADMIN", is_staff=True)
        self.prop = Property.objects.create(owner=self.owner, title="Test house", description="d", district="Gasabo",
                                            address="Kimironko", bedrooms=2, price=300000, status=S.PUBLISHED)


class WorkflowTests(Base):
    def book(self):
        self.client.force_login(self.cust)
        r = self.client.post(reverse("bookings:book", args=[self.prop.pk]),
                             {"visit_date": date.today() + timedelta(days=2), "note": "hi"})
        self.assertEqual(r.status_code, 302)
        return Booking.objects.get()

    def test_full_rental_flow(self):
        b = self.book()
        self.client.force_login(self.owner)
        self.client.post(reverse("bookings:action", args=[b.pk, "approve"]))
        b.refresh_from_db(); self.assertEqual(b.status, "APPROVED")
        self.client.force_login(self.cust)
        r = self.client.post(reverse("bookings:pay", args=[b.pk]), {"method": "MTN_MOMO", "phone": "0788123456", "amount": 300000})
        self.assertRedirects(r, reverse("bookings:receipt", args=[b.pk]))
        b.refresh_from_db(); self.prop.refresh_from_db()
        self.assertEqual(b.status, "PAID"); self.assertEqual(self.prop.status, S.RESERVED)
        self.assertTrue(b.payment.verify())
        self.client.force_login(self.owner)
        self.client.post(reverse("bookings:action", args=[b.pk, "complete"]))
        self.prop.refresh_from_db(); self.assertEqual(self.prop.status, S.CLOSED)
        self.client.post(reverse("listings:reopen", args=[self.prop.pk]))
        self.prop.refresh_from_db(); self.assertEqual(self.prop.status, S.PUBLISHED)

    def test_failed_payment_keeps_booking_approved(self):
        b = self.book(); b.confirm()
        self.client.force_login(self.cust)
        self.client.post(reverse("bookings:pay", args=[b.pk]), {"method": "MTN_MOMO", "phone": "0788120000", "amount": 100000})
        b.refresh_from_db(); self.prop.refresh_from_db()
        self.assertEqual(b.status, "APPROVED"); self.assertEqual(self.prop.status, S.PUBLISHED)
        self.assertEqual(b.payment.status, Payment.Status.FAILED)

    def test_wrong_network_number_fails(self):
        b = self.book(); b.confirm()
        self.client.force_login(self.cust)
        self.client.post(reverse("bookings:pay", args=[b.pk]), {"method": "AIRTEL_MONEY", "phone": "0788123456", "amount": 100000})
        b.refresh_from_db(); self.assertEqual(b.status, "APPROVED")

    def test_cancel_paid_booking_releases_property(self):
        b = self.book(); b.confirm()
        p = Payment.objects.create(booking=b, amount=1000, method="MTN_MOMO", phone="0788123456"); p.process()
        b.refresh_from_db(); b.cancel(); self.prop.refresh_from_db(); p.refresh_from_db()
        self.assertEqual(self.prop.status, S.PUBLISHED); self.assertEqual(p.status, "REFUNDED")

    def test_customer_cannot_approve(self):
        b = self.book()
        r = self.client.post(reverse("bookings:action", args=[b.pk, "approve"]))
        self.assertEqual(r.status_code, 403)


class ListingTests(Base):
    def test_state_machine_rejects_illegal_move(self):
        self.prop.status = S.DRAFT
        with self.assertRaises(InvalidTransition):
            self.prop.transition(S.PUBLISHED)

    def test_verification_flow(self):
        self.client.force_login(self.owner)
        self.client.post(reverse("listings:create"), {
            "title": "New", "listing_type": "RENT", "property_type": "HOUSE", "district": "Huye",
            "address": "Butare", "bedrooms": 2, "price": 100000, "description": "x", "submit_now": "1"})
        p = Property.objects.get(title="New"); self.assertEqual(p.status, S.PENDING)
        self.assertEqual(self.client.get(reverse("listings:list")).context["page"].paginator.count, 1)  # still hidden
        self.client.force_login(self.admin)
        self.client.post(reverse("listings:verify_decision", args=[p.pk, "reject"]), {"reason": "blurry photos"})
        p.refresh_from_db(); self.assertEqual(p.status, S.REJECTED)
        self.client.force_login(self.owner)
        self.client.post(reverse("listings:edit", args=[p.pk]), {
            "title": "New", "listing_type": "RENT", "property_type": "HOUSE", "district": "Huye",
            "address": "Butare", "bedrooms": 2, "price": 100000, "description": "better", "submit_now": "1"})
        p.refresh_from_db(); self.assertEqual(p.status, S.PENDING)
        self.client.force_login(self.admin)
        self.client.post(reverse("listings:verify_decision", args=[p.pk, "approve"]))
        p.refresh_from_db(); self.assertEqual(p.status, S.PUBLISHED)

    def test_customer_cannot_post_property(self):
        self.client.force_login(self.cust)
        self.assertEqual(self.client.get(reverse("listings:create")).status_code, 403)

    def test_search_filters(self):
        Property.objects.create(owner=self.owner, title="Cheap room", description="d", district="Huye",
                                address="x", bedrooms=1, price=50000, status=S.PUBLISHED)
        r = self.client.get(reverse("listings:list"), {"district": "Huye"})
        self.assertEqual([p.title for p in r.context["page"]], ["Cheap room"])
        r = self.client.get(reverse("listings:list"), {"max_price": 100000})
        self.assertEqual(r.context["page"].paginator.count, 1)

    def test_draft_hidden_from_public(self):
        self.prop.status = S.DRAFT; self.prop.save()
        self.assertEqual(self.client.get(self.prop.get_absolute_url()).status_code, 404)

    def test_chat_roundtrip(self):
        self.client.force_login(self.cust)
        self.client.post(reverse("chat:thread", args=[self.owner.pk]), {"content": "Is it available?"})
        self.client.force_login(self.owner)
        self.assertContains(self.client.get(reverse("chat:inbox")), "Is it available?")
