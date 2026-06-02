from django.urls import path

from portal import views

urlpatterns = [
    path("", views.LookupView.as_view(), name="lookup"),
    path(
        "<str:order_number>/articles/",
        views.ArticlesView.as_view(),
        name="articles",
    ),
    path(
        "<str:order_number>/return/confirm/",
        views.ReturnConfirmView.as_view(),
        name="return_confirm",
    ),
    path(
        "<str:order_number>/return/submit/",
        views.ReturnSubmitView.as_view(),
        name="return_submit",
    ),
    path(
        "<str:order_number>/return/success/",
        views.ReturnSuccessView.as_view(),
        name="return_success",
    ),
]
