"""URL:er för läs-API:et, version 1."""

from rest_framework.routers import DefaultRouter

from .views import AnsvarigEnhetViewSet, ArkivbildareViewSet

app_name = 'api'

router = DefaultRouter()
router.register('arkivbildare', ArkivbildareViewSet, basename='arkivbildare')
router.register('ansvariga', AnsvarigEnhetViewSet, basename='ansvarig')

urlpatterns = router.urls
