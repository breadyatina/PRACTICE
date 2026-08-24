from django.contrib import admin
from .models import User, Artist, Release, Rarity, Card, UserCard, TradeOffer, TradeOfferCard, ReleaseArtist, ShopCard

admin.site.register(User)
admin.site.register(Artist)
admin.site.register(Release)
admin.site.register(Rarity)
admin.site.register(Card)
admin.site.register(UserCard)
admin.site.register(TradeOffer)
admin.site.register(TradeOfferCard)
admin.site.register(ReleaseArtist)
admin.site.register(ShopCard)