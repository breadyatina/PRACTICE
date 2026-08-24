from django.urls import re_path
from . import consumers

websocket_urlpatterns = [
    re_path(r'ws/trade/(?P<user_id>\d+)/$', consumers.TradeConsumer.as_asgi()),
]