from django.urls import path, include, re_path
from rest_framework.routers import DefaultRouter
from django.http import JsonResponse
from . import views
from .exports import procurements_export
from .search import SearchView
from .uploads import UploadView

router = DefaultRouter()
router.register(r'videos', views.VideoViewSet)
router.register(r'photos', views.PhotoViewSet)
router.register(r'news', views.NewsViewSet)
router.register(r'procurements', views.ProcurementViewSet)
router.register(r'local-acts', views.LocalActViewSet)
router.register(r'legislation', views.LegislationViewSet)

def health_check(request):
    return JsonResponse({
        'status': 'ok',
        'message': 'Server is running'
    })

urlpatterns = [
    re_path(r'^uploads/?$', UploadView.as_view(), name='uploads'),
    path('token/', views.ThrottledTokenObtainPairView.as_view(), name='token_obtain_pair'),
    path('token/refresh/', views.ThrottledTokenRefreshView.as_view(), name='token_refresh'),
    path('token/logout/', views.LogoutView.as_view(), name='token_logout'),
    
    re_path(r'^videos/?$', views.VideoViewSet.as_view({'get': 'list', 'post': 'create'})),
    re_path(r'^videos/(?P<pk>[^/.]+)/?$', views.VideoViewSet.as_view({'get': 'retrieve', 'put': 'update', 'delete': 'destroy'})),
    re_path(r'^photos/?$', views.PhotoViewSet.as_view({'get': 'list', 'post': 'create'})),
    re_path(r'^photos/(?P<pk>[^/.]+)/?$', views.PhotoViewSet.as_view({'get': 'retrieve', 'put': 'update', 'delete': 'destroy'})),
    re_path(r'^news/?$', views.NewsViewSet.as_view({'get': 'list', 'post': 'create'})),
    re_path(r'^news/(?P<pk>[^/.]+)/?$', views.NewsViewSet.as_view({'get': 'retrieve', 'put': 'update', 'delete': 'destroy'})),
    re_path(r'^procurements/?$', views.ProcurementViewSet.as_view({'get': 'list', 'post': 'create'})),
    path('procurements/export/', procurements_export),
    re_path(r'^procurements/(?P<pk>[^/.]+)/?$', views.ProcurementViewSet.as_view({'get': 'retrieve', 'put': 'update', 'delete': 'destroy'})),
    re_path(r'^procurement-notices/?$', views.ProcurementNoticeViewSet.as_view({'get': 'list', 'post': 'create'})),
    re_path(
        r'^procurement-notices/(?P<pk>\d+)/stages/?$',
        views.ProcurementNoticeViewSet.as_view({'post': 'save_stage'}),
    ),
    re_path(
        r'^procurement-notices/(?P<pk>\d+)/stages/(?P<kind>[a-z]+)/?$',
        views.ProcurementNoticeViewSet.as_view({'delete': 'delete_stage'}),
    ),
    re_path(r'^procurement-notices/(?P<pk>\d+)/cancel/?$', views.ProcurementNoticeViewSet.as_view({'post': 'cancel'})),
    re_path(
        r'^procurement-notices/(?P<pk>\d+)/?$',
        views.ProcurementNoticeViewSet.as_view({'get': 'retrieve', 'put': 'update', 'delete': 'destroy'}),
    ),
    re_path(r'^local-acts/?$', views.LocalActViewSet.as_view({'get': 'list', 'post': 'create'})),
    re_path(r'^local-acts/(?P<pk>[^/.]+)/?$', views.LocalActViewSet.as_view({'get': 'retrieve', 'put': 'update', 'delete': 'destroy'})),
    re_path(r'^legislation/?$', views.LegislationViewSet.as_view({'get': 'list', 'post': 'create'})),
    re_path(r'^legislation/(?P<pk>[^/.]+)/?$', views.LegislationViewSet.as_view({'get': 'retrieve', 'put': 'update', 'delete': 'destroy'})),
    re_path(r'^vacancies/?$', views.VacancyViewSet.as_view({'get': 'list', 'post': 'create'})),
    re_path(r'^vacancies/(?P<pk>[^/.]+)/?$', views.VacancyViewSet.as_view({'get': 'retrieve', 'put': 'update', 'patch': 'partial_update', 'delete': 'destroy'})),
    re_path(r'^vacancy-applications/?$', views.VacancyApplicationViewSet.as_view({'get': 'list', 'post': 'create'})),
    re_path(r'^vacancy-applications/export/?$', views.VacancyApplicationViewSet.as_view({'get': 'export'})),
    re_path(r'^vacancy-applications/(?P<pk>[^/.]+)/resume/?$', views.VacancyApplicationViewSet.as_view({'get': 'resume'})),
    re_path(r'^vacancy-applications/(?P<pk>[^/.]+)/?$', views.VacancyApplicationViewSet.as_view({'get': 'retrieve', 'patch': 'partial_update', 'delete': 'destroy'})),
    re_path(r'^complaints/?$', views.ComplaintViewSet.as_view({'get': 'list', 'post': 'create'})),
    re_path(r'^complaints/(?P<pk>[^/.]+)/photos/(?P<photo_id>\d+)/?$', views.ComplaintViewSet.as_view({'get': 'photo'})),
    re_path(r'^complaints/(?P<pk>[^/.]+)/reply/?$', views.ComplaintViewSet.as_view({'post': 'reply'})),
    re_path(r'^complaints/(?P<pk>[^/.]+)/?$', views.ComplaintViewSet.as_view({'get': 'retrieve', 'patch': 'partial_update', 'delete': 'destroy'})),
    
    re_path(r'^cleaning-map/?$', views.CleaningMapView.as_view()),
    re_path(r'^cleaning-map/streets/?$', views.StreetSearchView.as_view()),
    re_path(r'^cleaning-map/items/?$', views.CleaningMapItemViewSet.as_view({'get': 'list', 'post': 'create'})),
    re_path(
        r'^cleaning-map/items/(?P<pk>\d+)/?$',
        views.CleaningMapItemViewSet.as_view({'get': 'retrieve', 'put': 'update', 'patch': 'partial_update', 'delete': 'destroy'}),
    ),

    path('search/', SearchView.as_view()),
    path('site-settings/', views.SiteSettingsView.as_view()),
    path('health/', health_check),
    path('me/', views.me),
]