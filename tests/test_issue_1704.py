from django.test import Client, TransactionTestCase, override_settings
from django.urls import path
from ninja import NinjaAPI
from ninja.errors import HttpError
from someapp.models import Client as DBClient
from django.db import transaction, connections
from django.db.transaction import non_atomic_requests

api = NinjaAPI(urls_namespace="test_issue_1704")

@api.post("/http-error")
def http_error(request):
    DBClient.objects.create(key="test-http-error")
    raise HttpError(409, "Conflict")

@api.post("/value-error")
def value_error(request):
    DBClient.objects.create(key="test-value-error")
    raise ValueError("Something went wrong")

@api.post("/async-http-error")
async def async_http_error(request):
    await DBClient.objects.acreate(key="test-async-http-error")
    raise HttpError(409, "Conflict")

@api.post("/non-atomic")
@non_atomic_requests
def non_atomic(request):
    DBClient.objects.create(key="test-non-atomic")
    raise HttpError(409, "Conflict")

urlpatterns = [
    path("api/", api.urls),
]

@override_settings(ROOT_URLCONF=__name__)
class AtomicRequestsTestCase(TransactionTestCase):
    def test_manual_atomic_rollback(self):
        client = Client()
        with transaction.atomic():
            response = client.post("/api/http-error")
            assert response.status_code == 409
            assert transaction.get_rollback()

        exists = DBClient.objects.filter(key="test-http-error").exists()
        assert not exists

    def test_manual_atomic_value_error_rollback(self):
        client = Client()
        with transaction.atomic():
            try:
                response = client.post("/api/value-error")
            except ValueError:
                pass
            assert transaction.get_rollback()

        exists = DBClient.objects.filter(key="test-value-error").exists()
        assert not exists

    def test_http_error_no_rollback_when_no_transaction(self):
        client = Client()
        response = client.post("/api/http-error")
        assert response.status_code == 409
        exists = DBClient.objects.filter(key="test-http-error").exists()
        assert exists

    def test_non_atomic_decorator(self):
        client = Client()
        with transaction.atomic():
            response = client.post("/api/non-atomic")
            assert response.status_code == 409
            assert not transaction.get_rollback()

        exists = DBClient.objects.filter(key="test-non-atomic").exists()
        assert exists
