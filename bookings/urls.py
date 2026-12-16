from django.urls import path

from . import views

app_name = "bookings"
urlpatterns = [
    path("property/<int:property_pk>/book/", views.book, name="book"),
    path("mine/", views.my_bookings, name="mine"),
    path("requests/", views.owner_requests, name="requests"),
    path("<int:pk>/pay/", views.pay, name="pay"),
    path("<int:pk>/receipt/", views.receipt, name="receipt"),
    path("<int:pk>/<str:action>/", views.booking_action, name="action"),
]
