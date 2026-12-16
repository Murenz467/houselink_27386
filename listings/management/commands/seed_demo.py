"""Populate HouseLink with realistic demo content.

    python manage.py seed_demo            # add / refresh demo data (safe to re-run)
    python manage.py seed_demo --reset    # wipe listings, bookings, chats and reviews first

The command is idempotent: properties are matched by title, so running it twice
does not create duplicates. All demo pictures are in `demo_images/real/`.
"""
import random
import re
from datetime import timedelta
from pathlib import Path

from django.conf import settings
from django.core.files.base import ContentFile
from django.core.management.base import BaseCommand
from django.db import transaction
from django.utils import timezone

from accounts.models import User
from bookings.models import Booking, Payment
from chat.models import Message
from listings import seed_data as data
from listings.models import Favorite, Photo, Property, Review

PASSWORD = "pass12345"
REAL_DIR = Path(settings.BASE_DIR) / "demo_images" / "real"
# Photos: listing title (start) -> demo_images/real/<name>.jpg
REAL_PHOTOS = {
    "Executive 4-bedroom villa in Nyarutarama": "house_18 house_20",
    "Modern 3-bedroom family home in Kimironko": "house_09",
    "2-bedroom house in Gikondo": "house_04",
    "Family house with garden in Kibagabaga": "house_05",
    "3-bedroom bungalow in Gacuriro": "house_06 house_22",
    "Newly built 5-bedroom villa in Kinyinya": "house_01 house_21",
    "3-bedroom house in Masaka": "house_16",
    "4-bedroom family house in Gahanga": "house_12",
    "Lakeview 3-bedroom house in Gisenyi": "house_02",
    "Lakeshore holiday villa in Gisenyi": "house_19",
    "Cosy 2-bedroom house in Musanze": "house_17 house_23",
    "3-bedroom family house in Huye": "house_11",
    "3-bedroom house in Rusizi": "house_14",
    "Modern 3-bedroom home in Rwamagana": "house_13",
    "Executive 3-bedroom townhouse in Kibagabaga": "house_08",
    "4-bedroom house in Nyamata": "house_15",
    "Furnished studio in Remera": "apartment_01",
    "Furnished studio in Kigali city centre": "apartment_01",
    "Furnished 1-bedroom apartment in Remera": "apartment_01",
}
# Used for listings not named above; listings of one type take turns.
BY_TYPE = {
    "HOUSE": ["villa"],
    "APARTMENT": ["apartment_living_room", "apartment_building"],
    "ROOM": ["apartment_01"],
    "OFFICE": ["apartment_building"],
    "COMMERCIAL": ["apartment_building"],
}
# File names of earlier demo pictures, which get replaced (other uploads are kept).
OLD_DEMO = re.compile(r"(house|villa|apartment|room|office|shop)_\d_\d|(house|apartment)_\d\d|apartment_(building|living_room)|villa[_.]")
S = Property.Status


def pick_photos(title, kind, n):
    """Pictures for a listing: its own if named above, else one for its type."""
    named = next((v for t, v in REAL_PHOTOS.items() if title.startswith(t)), None)
    names = named.split() if named else [BY_TYPE[kind][n % len(BY_TYPE[kind])]]
    return [REAL_DIR / f"{name}.jpg" for name in names]


def build_description(row):
    title, kind, listing, district, address, beds, baths, sqm, furnished, parking, amenities, price, agent, blurb, status, featured = row
    area_key = next((k for k in data.AREAS if k.lower() in address.lower()), None)
    where = data.AREAS.get(area_key or "", f"in {district} District")
    parts = [blurb]
    if kind in ("OFFICE", "COMMERCIAL"):
        parts.append(f"The space measures about {sqm} m² with {baths} washroom{'s' if baths != 1 else ''}"
                     f"{' and on-site parking' if parking else ''}.")
    else:
        parts.append(f"The property has {beds} bedroom{'s' if beds != 1 else ''} and {baths} bathroom{'s' if baths != 1 else ''} "
                     f"on about {sqm} m²{', and comes fully furnished' if furnished else ''}"
                     f"{', with parking on site' if parking else ''}.")
    parts.append(f"Location: {address}, {district}: {where}.")
    if listing == "RENT":
        parts.append("Rent is quoted per month. Deposit and advance payment are agreed with the agent at signing. "
                     "Request a viewing through HouseLink and the agent will confirm a time.")
    else:
        parts.append("Serious buyers can request a viewing and discuss price and documents directly with the agent. "
                     "A reservation deposit can be paid securely with Mobile Money.")
    return "\n\n".join(parts)


class Command(BaseCommand):
    help = "Create realistic demo users, listings, photos, reviews, bookings and messages."

    def add_arguments(self, parser):
        parser.add_argument("--reset", action="store_true", help="Delete existing listings, bookings, chats first.")

    @transaction.atomic
    def handle(self, *args, **opts):
        rnd = random.Random(2026)
        now = timezone.now()

        if opts["reset"]:
            for model in (Message, Review, Favorite, Payment, Booking, Photo, Property):
                model.objects.all().delete()
            self.stdout.write("Existing listings, bookings, chats and reviews removed.")
        # Remove the old one-line placeholder listings from earlier versions.
        Property.objects.filter(description__startswith="Demo listing.").delete()

        # ---- people (needed as owners / customers of the data below) ----
        admin, _ = User.objects.get_or_create(username="admin", defaults=dict(
            email="admin@houselink.rw", role="ADMIN", is_staff=True, is_superuser=True,
            first_name="HouseLink", last_name="Admin"))
        admin.set_password(PASSWORD); admin.save()

        agents = {}
        for username, first, last, agency, district, phone, bio in data.AGENTS:
            u, _ = User.objects.get_or_create(username=username, defaults=dict(email=f"{username}@houselink.rw"))
            u.role, u.verified, u.is_active = "OWNER", True, True
            u.first_name, u.last_name, u.agency_name = first, last, agency
            u.district, u.phone, u.bio = district, phone, bio
            u.set_password(PASSWORD); u.save()
            agents[username] = u
        customers = {}
        for username, first, last, phone, loc, budget in data.CUSTOMERS:
            u, _ = User.objects.get_or_create(username=username, defaults=dict(email=f"{username}@houselink.rw"))
            u.role, u.first_name, u.last_name, u.phone = "CUSTOMER", first, last, phone
            u.preferred_location, u.budget = loc, budget
            u.set_password(PASSWORD); u.save()
            customers[username] = u

        # ---- listings ----
        counters, props = {}, {}
        for i, row in enumerate(data.PROPERTIES):
            (title, kind, listing, district, address, beds, baths, sqm, furnished, parking,
             amenities, price, agent, blurb, status, featured) = row
            prop, created = Property.objects.get_or_create(title=title, defaults=dict(
                owner=agents[agent], property_type=kind, listing_type=listing, district=district,
                address=address, bedrooms=beds, bathrooms=baths, area_sqm=sqm, furnished=furnished,
                parking=parking, amenities=amenities, price=price, description=build_description(row),
                status=status, is_featured=featured,
                rejection_reason=("Please upload at least 3 clear photos and confirm the monthly rent."
                                  if status == "REJECTED" else "")))
            if not created:  # refresh details of an existing demo listing
                Property.objects.filter(pk=prop.pk).update(
                    owner=agents[agent], property_type=kind, listing_type=listing, district=district,
                    address=address, bedrooms=beds, bathrooms=baths, area_sqm=sqm, furnished=furnished,
                    parking=parking, amenities=amenities, price=price, description=build_description(row),
                    status=status, is_featured=featured)
            counters[kind] = counters.get(kind, 0) + 1
            for old in prop.photos.all():
                if OLD_DEMO.match(Path(old.image.name).name):
                    old.delete()
            if not prop.photos.exists():
                for path in pick_photos(title, kind, counters[kind]):
                    Photo.objects.create(property=prop, image=ContentFile(path.read_bytes(), name=path.name))
            # Spread listing dates across the last ~90 days and give published ones a view count.
            days_ago = rnd.randint(2, 90) if i else 1
            Property.objects.filter(pk=prop.pk).update(
                created_at=now - timedelta(days=days_ago, hours=rnd.randint(0, 20)),
                view_count=rnd.randint(40, 900) if status in (S.PUBLISHED, S.RESERVED, S.CLOSED) else 0)
            props[title] = prop

        def find(prefix):
            return next(p for t, p in props.items() if t.startswith(prefix))

        # ---- bookings (+ payments for paid / completed) ----
        today = timezone.localdate()
        Payment.objects.all().delete()   # rebuilt below so re-running never duplicates
        Booking.objects.all().delete()
        bookings = {}
        for cust, prefix, offset, status, note in data.BOOKINGS:
            prop = find(prefix)
            b = Booking.objects.create(property=prop, customer=customers[cust],
                                       visit_date=today + timedelta(days=offset), note=note, status=status)
            Booking.objects.filter(pk=b.pk).update(created_at=now - timedelta(days=abs(offset) + rnd.randint(1, 4)))
            if status in ("PAID", "COMPLETED"):
                deposit = prop.price if prop.listing_type == "RENT" else prop.price // 10
                method = rnd.choice(["MTN_MOMO", "AIRTEL_MONEY"])
                phone = customers[cust].phone
                if method == "AIRTEL_MONEY" and not phone.startswith(("072", "073")):
                    method = "MTN_MOMO"
                if method == "MTN_MOMO" and not phone.startswith(("078", "079")):
                    method = "AIRTEL_MONEY"
                Payment.objects.create(booking=b, amount=deposit, method=method, phone=phone,
                                       status="SUCCESS", reference=f"{'MTN' if method == 'MTN_MOMO' else 'AIR'}-{rnd.randrange(16**10):010X}")
            bookings[(cust, prefix)] = b

        # ---- reviews (reviewers get an approved past viewing so the site's own rule holds) ----
        Review.objects.all().delete()
        reviewable = [p for p in props.values() if p.status in (S.PUBLISHED, S.CLOSED, S.RESERVED)]
        custs = list(customers.values())
        for prop in reviewable:
            for cust in rnd.sample(custs, rnd.choice([0, 1, 1, 2, 3])):
                rating = rnd.choices([5, 4, 3], weights=[55, 35, 10])[0]
                if not prop.bookings.filter(customer=cust).exists():
                    Booking.objects.create(property=prop, customer=cust, status="APPROVED",
                                           visit_date=today - timedelta(days=rnd.randint(8, 60)))
                r = Review.objects.create(property=prop, customer=cust, rating=rating,
                                          comment=rnd.choice(data.REVIEW_TEXTS[rating]))
                Review.objects.filter(pk=r.pk).update(created_at=now - timedelta(days=rnd.randint(1, 50)))

        # ---- favourites ----
        Favorite.objects.all().delete()
        published = [p for p in props.values() if p.status == S.PUBLISHED]
        for cust in custs:
            for prop in rnd.sample(published, 4):
                Favorite.objects.create(user=cust, property=prop)

        # ---- conversations ----
        Message.objects.all().delete()
        for cust, agent, prefix, days_ago, lines in data.CHATS:
            prop, t = find(prefix), now - timedelta(days=days_ago)
            for n, (from_cust, text) in enumerate(lines):
                sender, rcpt = (customers[cust], agents[agent]) if from_cust else (agents[agent], customers[cust])
                last = n == len(lines) - 1
                m = Message.objects.create(sender=sender, recipient=rcpt, property=prop, content=text,
                                           is_read=not (last and rcpt.role == "CUSTOMER" and rnd.random() < .7))
                Message.objects.filter(pk=m.pk).update(sent_at=t + timedelta(hours=3 * n))

        self.stdout.write(self.style.SUCCESS(
            f"Demo data ready: {Property.objects.count()} properties, {Booking.objects.count()} bookings, "
            f"{Review.objects.count()} reviews, {Message.objects.count()} messages."))
        self.stdout.write(f"Logins (password {PASSWORD}): admin, owner1..owner8 (agents), customer1..customer6.")
