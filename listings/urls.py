from django.urls import path

from . import views

app_name = "listings"
urlpatterns = [
    path("", views.property_list, name="list"),
    path("property/new/", views.property_create, name="create"),
    path("property/<int:pk>/", views.property_detail, name="detail"),
    path("property/<int:pk>/edit/", views.property_edit, name="edit"),
    path("property/<int:pk>/submit/", views.property_submit, name="submit"),
    path("property/<int:pk>/delete/", views.property_delete, name="delete"),
    path("property/<int:pk>/reopen/", views.property_reopen, name="reopen"),
    path("property/<int:pk>/review/", views.review_create, name="review"),
    path("property/<int:pk>/favorite/", views.favorite_toggle, name="favorite"),
    path("my-properties/", views.my_properties, name="mine"),
    path("favorites/", views.favorites, name="favorites"),
    path("verify/", views.verify_queue, name="verify"),
    path("verify/<int:pk>/<str:decision>/", views.verify_decision, name="verify_decision"),
]
