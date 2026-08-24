from django.db import models
from django.contrib.auth.models import AbstractUser
from django.utils import timezone
import secrets


# -----------------------------------------------------------------------
# ПОЛЬЗОВАТЕЛИ
# Расширяем стандартную модель пользователя Django (AbstractUser).
# AbstractUser уже содержит поля username (логин) и password (пароль),
# а также всю логику хеширования пароля — нам остаётся добавить только
# игровые поля: никнейм, баланс нот и таймеры.
# -----------------------------------------------------------------------
class User(AbstractUser):
    # Никнейм — отображаемое имя в игре, отличается от логина (username)
    nickname = models.CharField(
        max_length=50,
        blank=True,
        null=True,
        verbose_name='Никнейм'
    )

    # Когда последний раз менялся никнейм — нужно для ограничения "раз в день"
    nickname_changed_at = models.DateTimeField(
        blank=True,
        null=True,
        verbose_name='Дата последней смены никнейма'
    )

    # Баланс игровой валюты — нот
    notes_balance = models.IntegerField(
        default=0,
        verbose_name='Баланс нот'
    )

    # Когда последний раз забирал карту — нужно для кулдауна 2 часа
    last_card_claim_at = models.DateTimeField(
        blank=True,
        null=True,
        verbose_name='Последнее получение карты'
    )

    # Дополнительные попытки для получения карт (без учета таймера)
    extra_attempts = models.IntegerField(
        default=0,
        verbose_name='Дополнительные попытки'
    )

    # Рулетка
    last_roulette_spin = models.DateTimeField(
        blank=True,
        null=True,
        verbose_name='Последнее использование рулетки'
    )

    email_confirmed = models.BooleanField(
        default=False,
        verbose_name='Email подтвержден')

    email_confirmation_token = models.CharField(
        max_length=100,
        blank=True,
        null=True,
        verbose_name='Токен подтверждения')

    token_created_at = models.DateTimeField(
        blank=True, null=True,
        verbose_name='Дата создания токена')

    class Meta:
        verbose_name = 'Пользователь'
        verbose_name_plural = 'Пользователи'

    def __str__(self):
        return self.username

    def generate_confirmation_token(self):
        """Генерирует токен для подтверждения email"""
        self.email_confirmation_token = secrets.token_urlsafe(32)
        self.token_created_at = timezone.now()
        self.save()
        return self.email_confirmation_token

    def is_token_valid(self):
        """Проверяет, действителен ли токен (24 часа)"""
        if not self.token_created_at:
            return False
        delta = timezone.now() - self.token_created_at
        return delta.total_seconds() < 24 * 3600  # 24 часа

    def can_claim_card(self):
        """
        Возвращает True если прошло более 2 часов с последнего получения карты
        (или если карту ещё ни разу не получали).
        """
        if self.last_card_claim_at is None:
            return True
        delta = timezone.now() - self.last_card_claim_at
        return delta.total_seconds() >= 2 * 3600

    def seconds_until_next_claim(self):
        """
        Возвращает сколько секунд осталось до следующего получения карты.
        Нужно для отображения обратного отсчёта на странице.
        """
        if self.last_card_claim_at is None:
            return 0
        delta = timezone.now() - self.last_card_claim_at
        remaining = 2 * 3600 - delta.total_seconds()
        return max(0, int(remaining))

    def can_change_nickname(self):
        """
        Возвращает True если никнейм ещё не менялся
        или с последней смены прошло более 24 часов.
        """
        if self.nickname_changed_at is None:
            return True
        delta = timezone.now() - self.nickname_changed_at
        return delta.total_seconds() >= 24 * 3600

    def can_spin_roulette(self):
        """Проверяет, можно ли крутить рулетку (раз в 24 часа)"""
        if self.last_roulette_spin is None:
            return True
        delta = timezone.now() - self.last_roulette_spin
        return delta.total_seconds() >= 24 * 3600

    def seconds_until_roulette_spin(self):
        """Сколько секунд осталось до следующего кручения"""
        if self.last_roulette_spin is None:
            return 0
        delta = timezone.now() - self.last_roulette_spin
        remaining = 24 * 3600 - delta.total_seconds()
        return max(0, int(remaining))

# -----------------------------------------------------------------------
# АРТИСТЫ
# Отдельная таблица чтобы имя артиста не дублировалось в каждой карточке.
# -----------------------------------------------------------------------
class Artist(models.Model):
    name = models.CharField(
        max_length=100,
        verbose_name='Имя артиста'
    )

    class Meta:
        verbose_name = 'Артист'
        verbose_name_plural = 'Артисты'

    def __str__(self):
        return self.name


# -----------------------------------------------------------------------
# РЕЛИЗЫ (альбомы и синглы)
# Отдельная таблица чтобы название релиза не дублировалось в каждой карточке.
# release_type разделяет альбом и сингл — от этого зависит тип карточки.
# -----------------------------------------------------------------------
class Release(models.Model):
    RELEASE_TYPE_CHOICES = [
        ('album', 'Альбом'),
        ('single', 'Сингл'),
        ('song from album', 'Песня с альбома'),
        ('limited', 'Лимитированная')
    ]

    title = models.CharField(
        max_length=200,
        verbose_name='Название релиза'
    )
    release_type = models.CharField(
        max_length=15,
        choices=RELEASE_TYPE_CHOICES,
        verbose_name='Тип релиза'
    )

    class Meta:
        verbose_name = 'Релиз'
        verbose_name_plural = 'Релизы'

    def __str__(self):
        # Получаем всех артистов через промежуточную таблицу
        artists = ReleaseArtist.objects.filter(release=self)
        if artists.exists():
            main_artists = artists.filter(is_main=True)
            featured_artists = artists.filter(is_main=False)

            main_names = ', '.join([ra.artist.name for ra in main_artists])
            featured_names = ', '.join([ra.artist.name for ra in featured_artists])

            if main_names and featured_names:
                artists_str = f'{main_names} feat. {featured_names}'
            elif main_names:
                artists_str = main_names
            elif featured_names:
                artists_str = featured_names
            else:
                artists_str = 'Без артистов'
        else:
            artists_str = 'Без артистов'

        return f'{artists_str} — {self.title} ({self.get_release_type_display()})'

    def get_artists_display(self):
        """
        Возвращает строку с артистами в формате:
        "ГлавныйАртист feat. ФитовыйАртист1, ФитовыйАртист2"
        """
        release_artists = ReleaseArtist.objects.filter(release=self)

        main_artists = release_artists.filter(is_main=True)
        featured_artists = release_artists.filter(is_main=False)

        main_names = ', '.join([ra.artist.name for ra in main_artists])
        featured_names = ', '.join([ra.artist.name for ra in featured_artists])

        if main_names and featured_names:
            return f'{main_names} feat. {featured_names}'
        elif main_names:
            return main_names
        elif featured_names:
            return featured_names
        else:
            return 'Без артистов'


# -----------------------------------------------------------------------
# ПРОМЕЖУТОЧНАЯ ТАБЛИЦА ДЛЯ СВЯЗИ РЕЛИЗОВ И АРТИСТОВ
# Позволяет добавить несколько артистов на один релиз (фиты, коллаборации)
# -----------------------------------------------------------------------
class ReleaseArtist(models.Model):
    release = models.ForeignKey(
        Release,
        on_delete=models.CASCADE,
        verbose_name='Релиз'
    )
    artist = models.ForeignKey(
        Artist,
        on_delete=models.CASCADE,
        verbose_name='Артист'
    )
    is_main = models.BooleanField(
        default=True,
        verbose_name='Главный артист'
    )

    class Meta:
        verbose_name = 'Артист в релизе'
        verbose_name_plural = 'Артисты в релизах'
        unique_together = ('release', 'artist')

    def __str__(self):
        role = 'main' if self.is_main else 'featured'
        return f'{self.artist.name} - {self.release.title} (Роль: {role})'


# -----------------------------------------------------------------------
# РЕДКОСТИ
# Отдельная таблица чтобы количество нот за редкость не дублировалось
# в каждой карточке — при изменении правил меняем одну строку здесь.
# Примеры строк в этой таблице:
#   name='Альбом',          emoji='💽', notes_reward=10
#   name='Сингл',           emoji='📀',   notes_reward=5
#   name='Песня с альбома', emoji='💿',   notes_reward=1
# -----------------------------------------------------------------------
class Rarity(models.Model):
    name = models.CharField(
        max_length=50,
        verbose_name='Название редкости'
    )
    emoji = models.CharField(
        max_length=10,
        verbose_name='Эмодзи редкости'
    )
    notes_reward = models.IntegerField(
        verbose_name='Нот за получение карты этой редкости'
    )

    class Meta:
        verbose_name = 'Редкость'
        verbose_name_plural = 'Редкости'

    def __str__(self):
        return f'{self.emoji} {self.name}'


# -----------------------------------------------------------------------
# КАРТОЧКИ (каталог всех карточек в игре)
# card_image — файл картинки хранится на сервере (не URL на сторонний сайт).
# -----------------------------------------------------------------------
class Card(models.Model):
    release = models.ForeignKey(
        Release,
        on_delete=models.CASCADE,
        verbose_name='Релиз'
    )
    rarity = models.ForeignKey(
        Rarity,
        on_delete=models.CASCADE,
        verbose_name='Редкость'
    )

    # Картинка карточки: на переднем плане артист, на заднем — обложка релиза
    card_image = models.ImageField(
        upload_to='cards/',
        verbose_name='Картинка карточки'
    )

    class Meta:
        verbose_name = 'Карточка'
        verbose_name_plural = 'Карточки'

    def __str__(self):
        artists = self.release.get_artists_display()
        return f'{self.rarity.emoji} {artists} — {self.release.title}'

    def get_description(self):
        """
        Возвращает описание карточки для отображения под картинкой:
        эмодзи редкости + артисты + название работы.
        """
        artists = self.release.get_artists_display()
        return f'{self.rarity.emoji} {artists} — {self.release.title}'

    def is_in_shop(self):
        """Проверяет, доступна ли карта в магазине"""
        return ShopCard.objects.filter(card=self, is_available=True).exists()

    def get_shop_price(self):
        """Возвращает цену карты в магазине или None"""
        shop_card = ShopCard.objects.filter(card=self, is_available=True).first()
        return shop_card.price if shop_card else None


# -----------------------------------------------------------------------
# КОЛЛЕКЦИЯ ПОЛЬЗОВАТЕЛЯ
# Связь "многие-ко-многим" между пользователем и карточками.
# quantity хранит количество копий карточки у пользователя.
# unique_together гарантирует что у одного пользователя не будет
# двух разных строк с одной и той же карточкой — только quantity растёт.
# -----------------------------------------------------------------------
class UserCard(models.Model):
    user = models.ForeignKey(
        User,
        on_delete=models.CASCADE,
        verbose_name='Пользователь'
    )
    card = models.ForeignKey(
        Card,
        on_delete=models.CASCADE,
        verbose_name='Карточка'
    )
    quantity = models.IntegerField(
        default=1,
        verbose_name='Количество копий'
    )
    obtained_at = models.DateTimeField(
        auto_now_add=True,
        verbose_name='Дата первого получения'
    )

    class Meta:
        verbose_name = 'Карточка пользователя'
        verbose_name_plural = 'Карточки пользователей'
        # Запрет дубликатов строк: у одного юзера одна карточка = одна строка
        unique_together = ('user', 'card')

    def __str__(self):
        return f'{self.user.username} — {self.card} x{self.quantity}'


# -----------------------------------------------------------------------
# ПРЕДЛОЖЕНИЯ ОБМЕНА
# Хранит факт существования обмена между двумя пользователями и его статус.
# Статусы:
#   pending   — отправитель предложил карты, ждёт ответа получателя
#   countered — получатель предложил карты в ответ, ждёт подтверждения отправителя
#   completed — обмен совершён, карты переданы
#   declined  — одна из сторон отказалась
# -----------------------------------------------------------------------
class TradeOffer(models.Model):
    STATUS_CHOICES = [
        ('pending', 'Отправитель ожидает ответа'),
        ('countered', 'Получатель предложил карты в ответ'),
        ('completed', 'Обмен совершён'),
        ('declined', 'Отклонено'),
    ]

    sender = models.ForeignKey(
        User,
        on_delete=models.CASCADE,
        related_name='sent_trades',
        verbose_name='Отправитель'
    )
    receiver = models.ForeignKey(
        User,
        on_delete=models.CASCADE,
        related_name='received_trades',
        verbose_name='Получатель'
    )
    status = models.CharField(
        max_length=15,
        choices=STATUS_CHOICES,
        default='pending',
        verbose_name='Статус'
    )
    created_at = models.DateTimeField(
        auto_now_add=True,
        verbose_name='Дата создания'
    )
    updated_at = models.DateTimeField(
        auto_now=True,
        verbose_name='Дата последнего изменения'
    )

    class Meta:
        verbose_name = 'Предложение обмена'
        verbose_name_plural = 'Предложения обмена'

    def __str__(self):
        return f'Обмен #{self.pk}: {self.sender.username} → {self.receiver.username} [{self.get_status_display()}]'


# -----------------------------------------------------------------------
# КАРТОЧКИ В ОБМЕНЕ
# Хранит конкретные карточки каждой стороны внутри одного предложения.
# side = 'sender'   — карточки которые предлагает отправитель
# side = 'receiver' — карточки которые предлагает получатель в ответ
# quantity нужен на случай если игрок хочет отдать несколько копий одной карты.
# -----------------------------------------------------------------------
class TradeOfferCard(models.Model):
    SIDE_CHOICES = [
        ('sender', 'Отправитель'),
        ('receiver', 'Получатель'),
    ]

    trade_offer = models.ForeignKey(
        TradeOffer,
        on_delete=models.CASCADE,
        related_name='cards',
        verbose_name='Предложение обмена'
    )
    card = models.ForeignKey(
        Card,
        on_delete=models.CASCADE,
        verbose_name='Карточка'
    )
    side = models.CharField(
        max_length=10,
        choices=SIDE_CHOICES,
        verbose_name='Сторона обмена'
    )
    quantity = models.IntegerField(
        default=1,
        verbose_name='Количество'
    )

    class Meta:
        verbose_name = 'Карточка в обмене'
        verbose_name_plural = 'Карточки в обмене'

    def __str__(self):
        return f'{self.get_side_display()} отдаёт {self.card} x{self.quantity} (обмен #{self.trade_offer.pk})'


# -----------------------------------------------------------------------
# МАГАЗИН - ЭКСКЛЮЗИВНЫЕ КАРТЫ
# Хранит карты, которые доступны для покупки в магазине.
# Эти карты НЕ выпадают при обычном получении карт.
# -----------------------------------------------------------------------
class ShopCard(models.Model):
    card = models.ForeignKey(
        Card,
        on_delete=models.CASCADE,
        verbose_name='Карта'
    )
    price = models.IntegerField(
        default=50,
        verbose_name='Цена в нотах'
    )
    is_available = models.BooleanField(
        default=True,
        verbose_name='Доступна для покупки'
    )
    created_at = models.DateTimeField(
        auto_now_add=True,
        verbose_name='Дата добавления'
    )

    class Meta:
        verbose_name = 'Карта в магазине'
        verbose_name_plural = 'Карты в магазине'

    def __str__(self):
        return f'🛒 {self.card.get_description()} — {self.price} нот'


# -----------------------------------------------------------------------
# ИГРА "БОЛЬШЕ-МЕНЬШЕ"
# -----------------------------------------------------------------------
class GuessGame(models.Model):
    STATUS_CHOICES = [
        ('pending', 'Отправитель ожидает ответа'),
        ('active', 'Получатель угадывает'),
        ('completed', 'Завершена'),
        ('declined', 'Отклонена'),
    ]

    creator = models.ForeignKey(
        User,
        on_delete=models.CASCADE,
        related_name='created_guess_games',
        verbose_name='Создатель'
    )
    opponent = models.ForeignKey(
        User,
        on_delete=models.CASCADE,
        related_name='received_guess_games',
        verbose_name='Противник'
    )
    bet = models.IntegerField(
        verbose_name='Ставка (ноты)'
    )
    hidden_number = models.IntegerField(
        verbose_name='Загаданное число (1-100)'
    )
    displayed_number = models.IntegerField(
        verbose_name='Число на экране (2-99)'
    )
    status = models.CharField(
        max_length=15,
        choices=STATUS_CHOICES,
        default='pending',
        verbose_name='Статус'
    )
    opponent_choice = models.CharField(
        max_length=10,
        blank=True,
        null=True,
        choices=[('higher', 'Больше'), ('lower', 'Меньше')],
        verbose_name='Выбор противника'
    )
    winner = models.ForeignKey(
        User,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='won_guess_games',
        verbose_name='Победитель'
    )
    created_at = models.DateTimeField(
        auto_now_add=True,
        verbose_name='Дата создания'
    )
    updated_at = models.DateTimeField(
        auto_now=True,
        verbose_name='Дата обновления'
    )

    class Meta:
        verbose_name = 'Игра "Больше-меньше"'
        verbose_name_plural = 'Игры "Больше-меньше"'

    def __str__(self):
        return f'Игра #{self.pk}: {self.creator.username} vs {self.opponent.username} [{self.get_status_display()}]'

    def check_winner(self):
        """Определяет победителя на основе выбора противника"""
        if self.opponent_choice == 'higher':
            # Противник сказал, что загаданное число БОЛЬШЕ, чем displayed_number
            # Он выигрывает, если hidden_number > displayed_number
            if self.hidden_number > self.displayed_number:
                return self.opponent
            else:
                return self.creator
        elif self.opponent_choice == 'lower':
            # Противник сказал, что загаданное число МЕНЬШЕ, чем displayed_number
            # Он выигрывает, если hidden_number < displayed_number
            if self.hidden_number < self.displayed_number:
                return self.opponent
            else:
                return self.creator
        return None