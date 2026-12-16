import json, os, tempfile, time, statistics
from datetime import date, timedelta
from django.test import TestCase, Client, override_settings
from django.core.files.uploadedfile import SimpleUploadedFile as F
from django.conf import settings
from accounts.models import User, phone_validator
from accounts.services import featured_agents
from listings.models import Property as P, InvalidTransition, Favorite, Review
from bookings.models import Booking as B, Payment
from bookings.gateways import get_gateway
from bookings.forms import BookingForm
from chat.models import Message

GIF = b"GIF89a\x01\x00\x01\x00\x80\x00\x00\x00\x00\x00\xff\xff\xff!\xf9\x04\x00\x00\x00\x00\x00,\x00\x00\x00\x00\x01\x00\x01\x00\x00\x02\x02D\x01\x00;"
OUT = os.environ.get("QA_OUT", os.path.join(tempfile.gettempdir(), "qa.jsonl"))
CASES = []
def case(cid, req, comp, scen, exp):
    def deco(fn):
        def test(self):
            try:
                ok, actual = fn(self)
            except Exception as e:
                ok, actual = False, f"Unhandled {type(e).__name__}"
            with open(OUT, "a") as f:
                f.write(json.dumps(dict(id=cid, req=req, comp=comp, scen=scen, exp=exp, actual=actual, ok=bool(ok))) + "\n")
            self.assertTrue(ok, actual)
        setattr(Cases, "test_" + cid.replace("-", "_"), test)
        return fn
    return deco

@override_settings(MEDIA_ROOT=os.path.join(tempfile.gettempdir(), "qa_media"))
class Cases(TestCase):
    def setUp(self):
        mk = lambda n, r, **k: User.objects.create_user(n, f"{n}@x.rw", "pass12345", role=r, phone="0788123456", **k)
        self.own = mk("own", "OWNER", verified=True, district="Gasabo")
        self.cus = mk("cus", "CUSTOMER"); self.cus2 = mk("cus2", "CUSTOMER"); self.adm = mk("adm", "ADMIN")
        self.p = self.prop()
    def prop(self, **k):
        d = dict(owner=self.own, title="Kimironko house", description="d", district="Gasabo", address="a", price=500000, status="PUBLISHED")
        d.update(k); return P.objects.create(**d)
    def cl(self, u=None):
        c = Client(raise_request_exception=False)
        if u: c.force_login(u)
        return c
    def bk(self, status="APPROVED", u=None):
        return B.objects.create(property=self.p, customer=u or self.cus, visit_date=date.today(), status=status)
    def pay(self, b, amount, phone="0788123456", method="MTN_MOMO"):
        r = self.cl(b.customer).post(f"/bookings/{b.pk}/pay/", dict(method=method, phone=phone, amount=amount))
        b.refresh_from_db(); self.p.refresh_from_db(); return r
    def post_prop(self, photo=None, **k):
        d = dict(title="New", listing_type="RENT", property_type="HOUSE", district="Gasabo", address="a", bedrooms=1, price=1000, description="d")
        d.update(k)
        if photo: d["photos"] = photo
        return self.cl(self.own).post("/property/new/", d)

# ---- unit ----
@case("UT-01","FR-01","Phone validator","Valid and invalid Rwandan numbers","0788123456 and +250728123456 accepted; 0748123456 and 078812345 rejected")
def _(s):
    res=[]
    for n in ["0788123456","+250728123456","0748123456","078812345"]:
        try: phone_validator(n); res.append("accepted")
        except Exception: res.append("rejected")
    return res==["accepted","accepted","rejected","rejected"], ", ".join(res)
@case("UT-02","FR-02","Property.transition","Legal move DRAFT to PENDING","Status becomes PENDING")
def _(s):
    p=s.prop(status="DRAFT"); p.transition("PENDING"); return p.status=="PENDING", f"Status {p.status}"
@case("UT-03","FR-02","Property.transition","Illegal move DRAFT to PUBLISHED","InvalidTransition raised; status unchanged")
def _(s):
    p=s.prop(status="DRAFT")
    try: p.transition("PUBLISHED"); return False,"Move allowed"
    except InvalidTransition: return p.status=="DRAFT","InvalidTransition raised; status DRAFT"
@case("UT-04","FR-05","Booking.confirm","Approve when property is reserved","InvalidTransition raised")
def _(s):
    s.p.transition("RESERVED"); b=s.bk("REQUESTED")
    try: b.confirm(); return False,"Approved"
    except InvalidTransition: return True,"InvalidTransition raised"
@case("UT-05","FR-06","MTN gateway","MTN and non-MTN numbers","078 succeeds; 072 fails")
def _(s):
    g=get_gateway("MTN_MOMO"); a,b=g.charge("0788123456",1).success,g.charge("0728123456",1).success
    return a and not b, f"078 success={a}; 072 success={b}"
@case("UT-06","FR-06","Gateway failure path","Number ending 0000","Charge fails with a message")
def _(s):
    r=get_gateway("AIRTEL_MONEY").charge("+250728120000",1); return (not r.success) and bool(r.message), r.message or "Succeeded"
@case("UT-07","FR-09","featured_agents","District with an agent","The Gasabo agent is listed first")
def _(s):
    a=featured_agents("Gasabo"); return a[:1]==[s.own], f"First agent: {a[0].username if a else 'none'}"
@case("UT-08","FR-05","BookingForm","Visit date yesterday, today, tomorrow","Yesterday rejected; today and tomorrow accepted")
def _(s):
    r=[BookingForm({"visit_date":date.today()+timedelta(d)}).is_valid() for d in (-1,0,1)]
    return r==[False,True,True], f"valid: yesterday={r[0]}, today={r[1]}, tomorrow={r[2]}"

# ---- functional ----
def reg(s,**k):
    d=dict(username="new",first_name="A",last_name="B",email="n@x.rw",phone="",role="CUSTOMER",password1="Str0ng!pass9",password2="Str0ng!pass9"); d.update(k)
    s.cl().post("/accounts/register/",d); return User.objects.filter(username=d["username"]).exists()
@case("FT-01","FR-01","Registration","Customer registers with valid data","Account created")
def _(s):
    r=reg(s); return r, "Account created" if r else "Not created"
@case("FT-02","FR-01","Registration","Owner registers without phone","Registration refused")
def _(s):
    r=reg(s,role="OWNER"); return not r, "Account created" if r else "Refused"
@case("FT-03","FR-01","Registration","Visitor submits role ADMIN","Registration refused")
def _(s):
    r=reg(s,role="ADMIN"); return not r, "Account created" if r else "Refused"
@case("FT-04","FR-04","Search filters","District and maximum price equal to a listing price","Matching listing shown, others hidden")
def _(s):
    s.prop(title="Huye villa",district="Huye",price=900000)
    t=s.cl().get("/?district=Gasabo&max_price=500000").context["page"].object_list
    n=[x.title for x in t]; return n==["Kimironko house"], f"Returned: {', '.join(n) or 'nothing'}"
@case("FT-05","FR-02","Listing price validation","Price 0 (boundary)","Listing refused")
def _(s):
    s.post_prop(price=0); r=P.objects.filter(title="New").exists(); return not r,"Listing saved" if r else "Refused"
@case("FT-06","FR-10","Photo upload","Upload a non-image file (evil.html)","File rejected")
def _(s):
    s.post_prop(photo=F("evil.html",b"<script>1</script>"))
    q=P.objects.filter(title="New").first(); n=q.photos.count() if q else 0
    return n==0, "File stored as a property photo" if n else "File rejected"
@case("FT-07","FR-05","Viewing request","Past visit date","No booking created")
def _(s):
    s.cl(s.cus).post(f"/bookings/property/{s.p.pk}/book/",{"visit_date":"2020-01-01"}); n=B.objects.count(); return n==0,f"{n} bookings created"
@case("FT-08","FR-05","Viewing request","Same customer requests the same property twice","Only one active request")
def _(s):
    c=s.cl(s.cus)
    for _i in range(2): c.post(f"/bookings/property/{s.p.pk}/book/",{"visit_date":date.today()})
    n=B.objects.count(); return n==1,f"{n} active requests created"
@case("FT-09","FR-06","Deposit amount","Pay 1 RWF on a 500,000 RWF property","Payment refused as below a valid deposit")
def _(s):
    b=s.bk(); s.pay(b,1); return b.status=="APPROVED", f"Booking {b.status}, property {s.p.status}"
@case("FT-10","FR-06","Deposit amount","Amount one franc above the price","Payment refused")
def _(s):
    b=s.bk(); s.pay(b,500001); return b.status=="APPROVED", f"Booking {b.status}"
@case("FT-11","FR-07","Chat","Thread URL with non-numeric property value","Page loads (HTTP 200)")
def _(s):
    r=s.cl(s.cus).get(f"/chat/{s.own.pk}/?property=abc"); return r.status_code==200,f"HTTP {r.status_code}"
@case("FT-12","FR-08","Review","Customer without approved viewing submits review","No review saved")
def _(s):
    s.cl(s.cus).post(f"/property/{s.p.pk}/review/",{"rating":5}); n=Review.objects.count(); return n==0,f"{n} reviews saved"
@case("FT-13","FR-08","Favorite redirect","'next' points to an external site","Redirect stays on HouseLink")
def _(s):
    r=s.cl(s.cus).post(f"/property/{s.p.pk}/favorite/",{"next":"https://evil.example/"}); u=r.headers.get("Location","")
    return not u.startswith("http"), f"Redirected to {u}"
@case("FT-14","FR-09","Agent directory","Anonymous visitor opens /accounts/agents/","Redirect to login")
def _(s):
    r=s.cl().get("/accounts/agents/"); u=r.headers.get("Location",""); return r.status_code==302 and "login" in u,f"HTTP {r.status_code} to login"

# ---- integration ----
@case("IT-01","FR-02","Listing view, model, database","Owner posts and submits a listing","Saved with status PENDING")
def _(s):
    s.post_prop(submit_now="1"); q=P.objects.get(title="New"); return q.status=="PENDING",f"Status {q.status}"
@case("IT-02","FR-03","Admin view and public search","Admin approves a pending listing","PUBLISHED and visible in search")
def _(s):
    p=s.prop(title="Pend",status="PENDING"); s.cl(s.adm).post(f"/verify/{p.pk}/approve/"); p.refresh_from_db()
    v="Pend" in [x.title for x in s.cl().get("/?q=Pend").context["page"].object_list]
    return p.status=="PUBLISHED" and v, f"{p.status}; visible={v}"
@case("IT-03","FR-06","Payment, gateway, booking, property","Valid full payment","Payment SUCCESS, booking PAID, property RESERVED")
def _(s):
    b=s.bk(); s.pay(b,500000); a=(b.payment.status,b.status,s.p.status); return a==("SUCCESS","PAID","RESERVED"),", ".join(a)
@case("IT-04","FR-06","Payment and gateway","Declined payment (number ending 0000)","Payment FAILED; booking and property unchanged")
def _(s):
    b=s.bk(); s.pay(b,500000,"0788120000"); a=(b.payment.status,b.status,s.p.status); return a==("FAILED","APPROVED","PUBLISHED"),", ".join(a)
@case("IT-05","FR-06","Booking, payment, property","Customer cancels a paid booking","REFUNDED, CANCELLED, PUBLISHED")
def _(s):
    b=s.bk(); s.pay(b,500000); s.cl(s.cus).post(f"/bookings/{b.pk}/cancel/"); b.refresh_from_db(); s.p.refresh_from_db()
    a=(Payment.objects.get(booking=b).status,b.status,s.p.status); return a==("REFUNDED","CANCELLED","PUBLISHED"),", ".join(a)
@case("IT-06","FR-07","Chat view, model, context processor","Customer messages owner","Owner has 1 unread; 0 after opening thread")
def _(s):
    s.cl(s.cus).post(f"/chat/{s.own.pk}/",{"content":"Hi"}); c=s.cl(s.own)
    a=c.get("/").context["unread_messages"]; c.get(f"/chat/{s.cus.pk}/"); b=c.get("/").context["unread_messages"]
    return (a,b)==(1,0), f"Unread {a}, then {b}"
@case("IT-07","FR-06","Booking access control","Another customer opens a receipt","HTTP 403")
def _(s):
    b=s.bk(); s.pay(b,500000); r=s.cl(s.cus2).get(f"/bookings/{b.pk}/receipt/"); return r.status_code==403,f"HTTP {r.status_code}"

# ---- system ----
@case("ST-01","FR-02","Post to completed rental","Post, verify, request, approve, pay, complete","Property CLOSED, booking COMPLETED")
def _(s):
    s.post_prop(submit_now="1",price=200000); q=P.objects.get(title="New")
    s.cl(s.adm).post(f"/verify/{q.pk}/approve/")
    s.cl(s.cus).post(f"/bookings/property/{q.pk}/book/",{"visit_date":date.today()}); b=B.objects.get(property=q)
    s.cl(s.own).post(f"/bookings/{b.pk}/approve/")
    s.cl(s.cus).post(f"/bookings/{b.pk}/pay/",dict(method="MTN_MOMO",phone="0788123456",amount=200000))
    s.cl(s.own).post(f"/bookings/{b.pk}/complete/"); b.refresh_from_db(); q.refresh_from_db()
    return (q.status,b.status)==("CLOSED","COMPLETED"),f"Property {q.status}, booking {b.status}"
@case("ST-02","FR-03","Reject, edit, resubmit","Admin rejects; owner edits and resubmits","Status returns to PENDING")
def _(s):
    p=s.prop(status="PENDING"); s.cl(s.adm).post(f"/verify/{p.pk}/reject/",{"reason":"x"})
    s.cl(s.own).post(f"/property/{p.pk}/edit/",dict(title="Fixed",listing_type="RENT",property_type="HOUSE",district="Gasabo",address="a",bedrooms=1,price=1000,description="d",submit_now="1"))
    p.refresh_from_db(); return p.status=="PENDING",f"Status {p.status}"
@case("ST-03","FR-06","Second customer after reservation","Two approved bookings; first pays, second tries","Second payment refused")
def _(s):
    a=s.bk(); b=s.bk(u=s.cus2); s.pay(a,500000); s.pay(b,500000); return b.status=="APPROVED",f"Second booking stays {b.status}"
@case("ST-04","FR-10","Production mode photo delivery","DEBUG off: request an uploaded photo","HTTP 200")
def _(s):
    s.post_prop(photo=F("ok.gif",b"GIF89a\x01\x00\x01\x00\x80\x00\x00\x00\x00\x00\xff\xff\xff!\xf9\x04\x00\x00\x00\x00\x00,\x00\x00\x00\x00\x01\x00\x01\x00\x00\x02\x02D\x01\x00;"))
    url=P.objects.get(title="New").photos.get().image.url; r=s.cl().get(url); return r.status_code==200,f"HTTP {r.status_code}"

# ---- non-functional ----
@case("NF-01","NFR-01","Response time","20 requests to home page, 40 listings, in-process","Median below 500 ms")
def _(s):
    for i in range(39): s.prop(title=f"L{i}")
    c=s.cl(); t=[]
    for _i in range(20):
        a=time.perf_counter(); c.get("/"); t.append((time.perf_counter()-a)*1000)
    m=statistics.median(t); return m<500,f"Median {m:.1f} ms, maximum {max(t):.1f} ms"
@case("NF-02","NFR-02","CSRF protection","POST without CSRF token","HTTP 403")
def _(s):
    r=Client(enforce_csrf_checks=True).post("/accounts/register/",{}); return r.status_code==403,f"HTTP {r.status_code}"

# ---- additional cases: defects found by exploratory testing (functional) ----
@case("FT-15","FR-10","Photo upload","Upload 30 photos to one listing","At most 20 photos accepted")
def _(s):
    s.post_prop(photo=[F(f"p{i}.gif",GIF,content_type="image/gif") for i in range(30)])
    q=P.objects.filter(title="New").first(); n=q.photos.count() if q else 0
    return n<=20, f"{n} photos stored for one listing"
@case("FT-16","FR-10","Photo upload","Upload a 15 MB image","Image rejected as too large (limit 5 MB)")
def _(s):
    s.post_prop(photo=F("big.gif",GIF+b"0"*(15*1024*1024),content_type="image/gif"))
    q=P.objects.filter(title="New").first(); n=q.photos.count() if q else 0
    return n==0, "15 MB file stored as a property photo" if n else "File rejected"
@case("FT-17","FR-05","Viewing request","Visit date five years in the future","No booking created")
def _(s):
    s.cl(s.cus).post(f"/bookings/property/{s.p.pk}/book/",{"visit_date":date.today()+timedelta(days=1825)}); n=B.objects.count()
    return n==0, f"{n} bookings created for a date five years ahead"
@case("FT-18","FR-04","Search filters","Minimum price (900,000) above maximum price (100,000)","A validation error is shown to the user")
def _(s):
    r=s.cl().get("/?min_price=900000&max_price=100000"); e=dict(r.context["form"].errors)
    return bool(e), f"Form errors: {e or 'none'}; page silently shows {len(r.context['page'].object_list)} results"
@case("FT-19","FR-07","Chat","Send a 200,000-character message","Message rejected or limited to 2,000 characters")
def _(s):
    s.cl(s.cus).post(f"/chat/{s.own.pk}/",{"content":"x"*200000}); n=max((len(m.content) for m in Message.objects.all()),default=0)
    return n<=2000, f"Longest stored message: {n} characters"
@case("FT-20","FR-02","Listing validation","Bedrooms 500 and size 0 m²","Listing refused")
def _(s):
    s.post_prop(title="Absurd",bedrooms=500,area_sqm=0); r=P.objects.filter(title="Absurd").exists()
    return not r, "Listing saved" if r else "Refused"
@case("FT-21","FR-02","Listing price validation","Price 999,999,999,999 RWF","Listing refused as unrealistic")
def _(s):
    s.post_prop(title="Huge",price=999999999999); r=P.objects.filter(title="Huge").exists()
    return not r, "Listing saved" if r else "Refused"

# ---- additional case (non-functional / security) ----
@case("NF-03","NFR-02","Brute-force protection","15 wrong passwords, then the correct password","Account temporarily locked; correct password refused")
def _(s):
    c=s.cl()
    for _i in range(15): c.post("/accounts/login/",{"username":"cus","password":"wrong"})
    c.post("/accounts/login/",{"username":"cus","password":"pass12345"}); ok="_auth_user_id" not in c.session
    return ok, "Locked" if ok else "Logged in: unlimited password guesses are allowed"