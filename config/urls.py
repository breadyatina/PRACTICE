from django.contrib import admin
from django.urls import path
from django.conf import settings
from django.conf.urls.static import static
from MusicCardGame import views

urlpatterns = [
    path('admin/', admin.site.urls),
    path('', views.home, name='home'),
    path('register/', views.register_view, name='register'),
    path('confirm-email/<str:token>/', views.confirm_email_view, name='confirm_email'),  # НОВЫЙ URL
    path('login/', views.login_view, name='login'),
    path('logout/', views.logout_view, name='logout'),
    path('profile/', views.profile_view, name='profile'),
    path('collection/', views.collection_view, name='collection'),
    path('get-card/', views.get_card_view, name='get_card'),
    path('check-card/', views.check_card_availability, name='check_card_availability'),
    path('trade/', views.trade_view, name='trade'),
    path('trade/create/', views.create_trade_view, name='create_trade'),
    path('trade/<int:trade_id>/', views.trade_detail_view, name='trade_detail'),
    path('shop/', views.shop_view, name='shop'),
    path('roulette/', views.roulette_view, name='roulette'),
    path('check-roulette/', views.check_roulette_availability, name='check_roulette_availability'),
    path('guess-game/', views.guess_game_view, name='guess_game'),
    path('guess-game/create/', views.create_guess_game, name='create_guess_game'),
    path('guess-game/<int:game_id>/', views.guess_game_detail, name='guess_game_detail'),
    path('guess-game/<int:game_id>/result/', views.guess_game_result, name='guess_game_result'),
]

if settings.DEBUG:
    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)
    urlpatterns += static(settings.STATIC_URL, document_root=settings.STATIC_ROOT)