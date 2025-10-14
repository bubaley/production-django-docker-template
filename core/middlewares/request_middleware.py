import json
import uuid
from datetime import datetime

from django.core.handlers.wsgi import WSGIRequest
from django.http import JsonResponse
from rest_framework_simplejwt.exceptions import AuthenticationFailed, InvalidToken

from core.utils.logger import Logg, request_context_var


class RequestMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response
        self._request = None

    def __call__(self, request: WSGIRequest):
        start_time = datetime.now()
        request_data = {'url': request.path, 'method': request.method}
        response = self._get_response(request)
        request_data.update(
            {
                'status_code': response.status_code,
                'duration': round((datetime.now() - start_time).total_seconds(), 3),
            }
        )
        level = 'INFO'
        if response.status_code in [400, 500]:
            level = 'WARNING' if response.status_code < 500 else 'ERROR'
            if request.GET:
                request_data['query'] = request.GET
            if request.body:
                request_data['body'] = self._process_request_body(request)
            request_data['response'] = getattr(response, 'data', None)
        Logg.log(level=level, e='request', **request_data)
        request_context_var.set(None)
        return response

    def _process_request_body(self, request: WSGIRequest):
        body = request.body
        try:
            return json.loads(body.decode('utf-8'))
        except (json.JSONDecodeError, UnicodeDecodeError):
            return str(body.decode('utf-8'))

    def _get_response(self, request):
        from rest_framework.views import APIView

        _request = APIView().initialize_request(request)
        try:
            setattr(request, '_force_auth_user', _request.user)
        except (InvalidToken, AuthenticationFailed) as e:
            return JsonResponse(e.detail, status=401)
        except Exception as e:
            return JsonResponse({'detail': str(e)}, status=401)

        request_id = str(uuid.uuid4())
        request.META['HTTP_X_REQUEST_ID'] = request_id
        request_context_var.set({'user_id': _request.user.pk, 'request_id': request_id})
        response = self.get_response(request)
        response['X-Request-ID'] = request_id
        return response
