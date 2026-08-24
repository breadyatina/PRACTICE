from django.shortcuts import render, redirect, get_object_or_404
from django.contrib.auth import login, authenticate, logout
from django.contrib.auth.decorators import login_required
from django.contrib import messages
from django.db.models import Q
from django.utils import timezone
from channels.layers import get_channel_layer
from asgiref.sync import async_to_sync
from django.http import JsonResponse
from django.core.mail import send_mail
from django.template.loader import render_to_string
from django.utils.html import strip_tags
from django.contrib.sites.shortcuts import get_current_site
from django.urls import reverse
from django.core.validators import validate_email
from django.core.exceptions import ValidationError
from django.conf import settings  # ← ДОБАВИТЬ!
import random

from .models import User, Card, UserCard, Rarity, ReleaseArtist, TradeOffer, TradeOfferCard, ShopCard, GuessGame

def home(request):
    """Главная страница"""
    return render(request, 'index.html')


def register_view(request):
    """Регистрация пользователя с подтверждением email"""
    if request.method == 'POST':
        username = request.POST.get('username')
        email = request.POST.get('email')
        password = request.POST.get('password')
        password2 = request.POST.get('password2')

        # Валидация email
        if not email:
            messages.error(request, 'Email обязателен для регистрации')
            return render(request, 'register.html')

        try:
            validate_email(email)
        except ValidationError:
            messages.error(request, 'Введите корректный email')
            return render(request, 'register.html')

        # Проверка на существование email
        if User.objects.filter(email=email).exists():
            messages.error(request, 'Пользователь с таким email уже существует')
            return render(request, 'register.html')

        if password != password2:
            messages.error(request, 'Пароли не совпадают')
            return render(request, 'register.html')

        if User.objects.filter(username=username).exists():
            messages.error(request, 'Пользователь с таким логином уже существует')
            return render(request, 'register.html')

        # Создаем пользователя (НО НЕ АКТИВИРУЕМ)
        user = User.objects.create_user(
            username=username,
            email=email,
            password=password,
            is_active=False  # Важно: пользователь не активен до подтверждения email
        )

        # Отправляем письмо с подтверждением
        try:
            send_confirmation_email(user, request)
            messages.success(request,
                             f'На почту {email} отправлено письмо с подтверждением. Перейдите по ссылке в письме для активации аккаунта.')
        except Exception as e:
            user.delete()  # Удаляем пользователя, если письмо не отправилось
            messages.error(request, 'Не удалось отправить письмо с подтверждением. Попробуйте позже.')
            return render(request, 'register.html')

        return redirect('login')

    return render(request, 'register.html')


def send_confirmation_email(user, request):
    """Отправляет письмо с подтверждением регистрации"""
    token = user.generate_confirmation_token()

    # Определяем протокол (http/https) и домен
    from django.conf import settings

    # Протокол
    protocol = 'https' if not settings.DEBUG else 'http'

    # Домен: для продакшена используем реальный домен, для разработки - из запроса
    if not settings.DEBUG:
        domain = 'echocardgame.ru'  # ← ВАШ ДОМЕН!
    else:
        current_site = get_current_site(request)
        domain = current_site.domain

    confirm_url = f"{protocol}://{domain}{reverse('confirm_email', kwargs={'token': token})}"

    # HTML шаблон письма
    html_message = f"""
    <html>
    <head>
        <style>
            body {{ font-family: Arial, sans-serif; background-color: #f4f4f4; padding: 20px; }}
            .container {{ max-width: 600px; margin: 0 auto; background: white; padding: 30px; border-radius: 10px; }}
            h1 {{ color: #6c3ce0; }}
            .btn {{ display: inline-block; padding: 12px 30px; background: #6c3ce0; color: white; text-decoration: none; border-radius: 5px; }}
            .footer {{ margin-top: 20px; color: #888; font-size: 12px; }}
        </style>
    </head>
    <body>
        <div class="container">
            <h1>🎵 Добро пожаловать в ECHO!</h1>
            <p>Привет, <strong>{user.username}</strong>!</p>
            <p>Спасибо за регистрацию в ECHO — Every Card Has Origins!</p>
            <p>Для завершения регистрации и активации аккаунта, пожалуйста, подтвердите свой email:</p>
            <p style="text-align: center; margin: 30px 0;">
                <a href="{confirm_url}" class="btn">Подтвердить email</a>
            </p>
            <p>Или скопируйте ссылку в браузер:</p>
            <p style="word-break: break-all; background: #f4f4f4; padding: 10px; border-radius: 5px; font-size: 14px;">
                {confirm_url}
            </p>
            <p>Ссылка действительна в течение 24 часов.</p>
            <p>Если вы не регистрировались на сайте ECHO, просто проигнорируйте это письмо.</p>
            <div class="footer">
                <p>© 2026 ECHO — Every Card Has Origins</p>
            </div>
        </div>
    </body>
    </html>
    """

    plain_message = strip_tags(html_message)

    send_mail(
        subject='Подтверждение регистрации в ECHO',
        message=plain_message,
        from_email='bebra2221v@gmail.com',
        recipient_list=[user.email],
        html_message=html_message,
        fail_silently=False,
    )


def confirm_email_view(request, token):
    """Подтверждение email по токену"""
    try:
        user = User.objects.get(email_confirmation_token=token, is_active=False)
    except User.DoesNotExist:
        messages.error(request, 'Неверный или устаревший токен подтверждения.')
        return redirect('login')

    # Проверяем, не истек ли токен
    if not user.is_token_valid():
        messages.error(request, 'Токен подтверждения истек. Запросите новое письмо.')
        return redirect('login')

    # Активируем пользователя
    user.is_active = True
    user.email_confirmed = True
    user.email_confirmation_token = None
    user.token_created_at = None
    user.save()

    messages.success(request, 'Email успешно подтвержден! Теперь вы можете войти в аккаунт.')
    return redirect('login')

def login_view(request):
    """Вход пользователя"""
    if request.method == 'POST':
        username = request.POST.get('username')
        password = request.POST.get('password')
        user = authenticate(request, username=username, password=password)

        if user is not None:
            if not user.is_active:
                messages.error(request, 'Ваш аккаунт не активирован. Подтвердите email, перейдя по ссылке в письме.')
                return render(request, 'login.html')
            login(request, user)
            messages.success(request, f'Добро пожаловать, {user.username}!')
            return redirect('home')
        else:
            messages.error(request, 'Неверный логин или пароль')

    return render(request, 'login.html')

def logout_view(request):
    """Выход пользователя"""
    logout(request)
    messages.info(request, 'Вы вышли из аккаунта')
    return redirect('home')


def send_websocket_notification(user_id, notification_type, message, sender_name, game_id=None, trade_id=None):
    """Универсальная функция для отправки WebSocket уведомлений"""
    try:
        channel_layer = get_channel_layer()

        payload = {
            'type': notification_type,
            'message': message,
            'sender': sender_name,
        }

        if game_id:
            payload['game_id'] = game_id
        if trade_id:
            payload['trade_id'] = trade_id

        async_to_sync(channel_layer.group_send)(
            f'trade_{user_id}',
            payload
        )
        print(f"✅ Уведомление отправлено пользователю {user_id}: {message}")
        return True
    except Exception as e:
        print(f"❌ WebSocket error: {e}")
        return False


@login_required
def profile_view(request):
    """Профиль пользователя"""
    if request.method == 'POST':
        nickname = request.POST.get('nickname')
        if nickname and request.user.can_change_nickname():
            request.user.nickname = nickname
            request.user.nickname_changed_at = timezone.now()
            request.user.save()
            messages.success(request, 'Никнейм успешно изменён!')
        elif nickname:
            messages.error(request, 'Никнейм можно менять только раз в 24 часа')
        return redirect('profile')

    # Вычисляем оставшееся время до смены никнейма
    can_change = request.user.can_change_nickname()
    seconds_until_change = 0

    if not can_change and request.user.nickname_changed_at:
        delta = timezone.now() - request.user.nickname_changed_at
        seconds_until_change = max(0, int(24 * 3600 - delta.total_seconds()))

    context = {
        'can_change_nickname': can_change,
        'seconds_until_change': seconds_until_change,
    }
    return render(request, 'profile.html', context)


@login_required
def collection_view(request):
    """Коллекция пользователя"""
    # Получаем все карточки пользователя
    user_cards = UserCard.objects.filter(
        user=request.user
    ).select_related(
        'card',
        'card__rarity',
        'card__release'
    )

    # Поиск
    search_query = request.GET.get('search', '').strip()
    if search_query:
        # Приводим поисковый запрос к нижнему регистру (работает и с кириллицей)
        search_lower = search_query.lower()

        # Получаем все карты пользователя и фильтруем в Python
        all_user_cards = list(user_cards)
        filtered_cards = []

        for user_card in all_user_cards:
            # Проверяем название релиза (регистронезависимо)
            title_lower = user_card.card.release.title.lower()
            title_match = search_lower in title_lower

            # Проверяем артистов (регистронезависимо)
            artists_match = False
            release_artists = ReleaseArtist.objects.filter(
                release=user_card.card.release
            ).select_related('artist')

            for ra in release_artists:
                artist_name_lower = ra.artist.name.lower()
                if search_lower in artist_name_lower:
                    artists_match = True
                    break

            if title_match or artists_match:
                filtered_cards.append(user_card)

        user_cards = filtered_cards

    # Фильтр по редкости
    rarity_filter = request.GET.get('rarity', '')
    if rarity_filter:
        if isinstance(user_cards, list):
            user_cards = [uc for uc in user_cards if uc.card.rarity.name == rarity_filter]
        else:
            user_cards = user_cards.filter(card__rarity__name=rarity_filter)

    # Получаем все редкости для фильтра
    rarities = Rarity.objects.all()

    context = {
        'user_cards': user_cards,
        'rarities': rarities,
        'search_query': search_query,
        'rarity_filter': rarity_filter,
    }
    return render(request, 'collection.html', context)


@login_required
def get_card_view(request):
    """Получение случайной карты"""
    if request.method == 'POST':
        # Проверяем, использует ли пользователь дополнительную попытку
        use_extra = request.POST.get('use_extra') == 'true'

        if use_extra:
            # Используем дополнительную попытку
            if request.user.extra_attempts <= 0:
                messages.error(request, 'У вас нет дополнительных попыток!')
                return redirect('get_card')

            # Списываем дополнительную попытку
            request.user.extra_attempts -= 1

        else:
            # Обычная попытка - проверяем таймер
            if not request.user.can_claim_card():
                seconds = request.user.seconds_until_next_claim()
                messages.error(request, f'Подождите {seconds // 60} минут до следующего получения')
                return redirect('get_card')

            # Обновляем время последнего получения
            request.user.last_card_claim_at = timezone.now()

        # Получаем все карты, КРОМЕ тех, что есть в магазине
        shop_card_ids = ShopCard.objects.filter(is_available=True).values_list('card_id', flat=True)
        all_cards = Card.objects.exclude(id__in=shop_card_ids)

        if not all_cards.exists():
            messages.error(request, 'В игре пока нет карт!')
            return redirect('get_card')

        # Выбираем случайную карту
        card = random.choice(all_cards)

        # Добавляем в коллекцию пользователя
        user_card, created = UserCard.objects.get_or_create(
            user=request.user,
            card=card,
            defaults={'quantity': 0}
        )
        user_card.quantity += 1
        user_card.save()

        # НАЧИСЛЯЕМ НОТЫ ВСЕГДА (и для обычной, и для дополнительной попытки)
        notes_reward = card.rarity.notes_reward
        request.user.notes_balance += notes_reward
        request.user.save()

        context = {
            'card': card,
            'notes_reward': notes_reward,
            'used_extra': use_extra,
        }
        return render(request, 'card_result.html', context)

    # Проверяем, доступно ли получение
    can_claim = request.user.can_claim_card()
    seconds_left = request.user.seconds_until_next_claim() if not can_claim else 0
    extra_attempts = request.user.extra_attempts

    context = {
        'can_claim': can_claim,
        'seconds_left': seconds_left,
        'extra_attempts': extra_attempts,
    }
    return render(request, 'get_card.html', context)


@login_required
def check_card_availability(request):
    """Проверяет, доступно ли получение карты"""
    can_claim = request.user.can_claim_card()
    seconds_left = request.user.seconds_until_next_claim() if not can_claim else 0

    return JsonResponse({
        'can_claim': can_claim,
        'seconds_left': seconds_left
    })


@login_required
def trade_view(request):
    """Обмен карточками"""
    # Получаем все активные предложения для пользователя
    received_offers = TradeOffer.objects.filter(
        receiver=request.user,
        status__in=['pending', 'countered']
    ).select_related('sender', 'receiver')

    sent_offers = TradeOffer.objects.filter(
        sender=request.user,
        status__in=['pending', 'countered']
    ).select_related('sender', 'receiver')

    # Общее количество активных предложений (сумма входящих и исходящих)
    total_active_offers = received_offers.count() + sent_offers.count()
    max_offers = 5  # Максимальное количество активных предложений

    # Проверяем, можно ли создать новое предложение
    can_create_offer = total_active_offers < max_offers

    # Вычисляем сколько еще доступно предложений
    available_offers = max_offers - total_active_offers

    context = {
        'received_offers': received_offers,
        'sent_offers': sent_offers,
        'total_active_offers': total_active_offers,
        'max_offers': max_offers,
        'can_create_offer': can_create_offer,
        'available_offers': available_offers,
    }
    return render(request, 'trade.html', context)


@login_required
def create_trade_view(request):
    """Создание предложения обмена"""
    if request.method == 'POST':
        receiver_username = request.POST.get('receiver')
        selected_cards_str = request.POST.get('selected_cards', '')

        # Разбиваем строку с ID через запятую
        selected_cards_ids = [id.strip() for id in selected_cards_str.split(',') if id.strip()]

        if not selected_cards_ids:
            messages.error(request, 'Выберите хотя бы одну карту для обмена')
            return redirect('trade')

        if len(selected_cards_ids) > 10:
            messages.error(request, 'Максимум 10 карт за один обмен')
            return redirect('trade')

        try:
            receiver = User.objects.get(username=receiver_username)
        except User.DoesNotExist:
            messages.error(request, 'Пользователь с таким логином не найден')
            return redirect('trade')

        if receiver == request.user:
            messages.error(request, 'Нельзя отправить обмен самому себе')
            return redirect('trade')

        # ПРОВЕРКА: есть ли уже активный обмен с этим пользователем
        existing_offer = TradeOffer.objects.filter(
            status__in=['pending', 'countered']
        ).filter(
            Q(sender=request.user, receiver=receiver) |
            Q(sender=receiver, receiver=request.user)
        ).exists()

        if existing_offer:
            messages.error(request, f'У вас уже есть активное предложение обмена с пользователем {receiver_username}!')
            return redirect('trade')

        # ПРОВЕРКА: не превышен ли лимит предложений у ОТПРАВИТЕЛЯ
        sender_total_active = TradeOffer.objects.filter(
            status__in=['pending', 'countered']
        ).filter(
            Q(sender=request.user) | Q(receiver=request.user)
        ).count()

        if sender_total_active >= 5:
            messages.error(request, 'У вас уже 5 активных предложений обмена! Максимум 5.')
            return redirect('trade')

        # ПРОВЕРКА: не превышен ли лимит предложений у ПОЛУЧАТЕЛЯ
        receiver_total_active = TradeOffer.objects.filter(
            status__in=['pending', 'countered']
        ).filter(
            Q(sender=receiver) | Q(receiver=receiver)
        ).count()

        if receiver_total_active >= 5:
            messages.error(request, f'У игрока {receiver_username} уже 5 активных предложений обмена! Он не может принимать новые.')
            return redirect('trade')

        # Создаем предложение обмена
        trade_offer = TradeOffer.objects.create(
            sender=request.user,
            receiver=receiver,
            status='pending'
        )

        # Добавляем карты
        added_count = 0
        for card_id_str in selected_cards_ids:
            try:
                card_id = int(card_id_str)
                # Проверяем, что у пользователя есть эта карта
                user_card = UserCard.objects.filter(
                    user=request.user,
                    card_id=card_id
                ).first()

                if user_card and user_card.quantity > 0:
                    TradeOfferCard.objects.create(
                        trade_offer=trade_offer,
                        card_id=card_id,
                        side='sender',
                        quantity=1
                    )
                    added_count += 1
            except ValueError:
                continue

        if added_count == 0:
            messages.error(request, 'Не удалось добавить карты для обмена')
            trade_offer.delete()
            return redirect('trade')

        # ОТПРАВКА WEBSOCKET УВЕДОМЛЕНИЯ ПОЛУЧАТЕЛЮ
        sender_name = request.user.nickname or request.user.username
        send_websocket_notification(
            receiver.id,
            'trade_notification',
            f'Вам поступило предложение обмена от {sender_name}',
            sender_name,
            trade_id=trade_offer.id
        )

        messages.success(request, f'Предложение обмена отправлено пользователю {receiver_username}')
        return redirect('trade')

    # GET запрос - показываем коллекцию для выбора
    user_cards = UserCard.objects.filter(
        user=request.user,
        quantity__gt=0
    ).select_related('card', 'card__rarity', 'card__release')

    # Поиск
    search_query = request.GET.get('search', '').strip()
    if search_query:
        search_lower = search_query.lower()
        all_user_cards = list(user_cards)
        filtered_cards = []

        for user_card in all_user_cards:
            title_lower = user_card.card.release.title.lower()
            title_match = search_lower in title_lower

            artists_match = False
            release_artists = ReleaseArtist.objects.filter(
                release=user_card.card.release
            ).select_related('artist')

            for ra in release_artists:
                artist_name_lower = ra.artist.name.lower()
                if search_lower in artist_name_lower:
                    artists_match = True
                    break

            if title_match or artists_match:
                filtered_cards.append(user_card)

        user_cards = filtered_cards

    # Фильтр по редкости
    rarity_filter = request.GET.get('rarity', '')
    if rarity_filter:
        user_cards = [uc for uc in user_cards if uc.card.rarity.name == rarity_filter]

    # Находим ID карт, которые уже участвуют в активных обменах (только исходящие)
    outgoing_trades = TradeOffer.objects.filter(
        sender=request.user,
        status__in=['pending', 'countered']
    )

    traded_card_ids = TradeOfferCard.objects.filter(
        trade_offer__in=outgoing_trades
    ).values_list('card_id', flat=True).distinct()

    # Получаем ID уже выбранных карт из GET-параметров
    selected_ids_str = request.GET.get('selected', '')
    selected_ids = [id.strip() for id in selected_ids_str.split(',') if id.strip()]
    selected_ids = [int(id) for id in selected_ids if id.isdigit()]

    # Помечаем карты
    for user_card in user_cards:
        user_card.is_in_trade = user_card.card.id in traded_card_ids
        user_card.is_selected = user_card.card.id in selected_ids

    # Получаем все редкости для фильтра
    rarities = Rarity.objects.all()

    context = {
        'user_cards': user_cards,
        'traded_card_ids': list(traded_card_ids),
        'search_query': search_query,
        'rarity_filter': rarity_filter,
        'selected_ids': selected_ids,
        'rarities': rarities,
    }
    return render(request, 'create_trade.html', context)


@login_required
def trade_detail_view(request, trade_id):
    """Просмотр предложения обмена"""
    trade_offer = get_object_or_404(TradeOffer, id=trade_id)

    # Проверяем, что пользователь участвует в обмене
    if request.user not in [trade_offer.sender, trade_offer.receiver]:
        messages.error(request, 'У вас нет доступа к этому обмену')
        return redirect('trade')

    if request.method == 'POST':
        action = request.POST.get('action')

        if action == 'accept':
            # Совершить обмен
            trade_offer.status = 'completed'
            trade_offer.save()

            # Передаем карты
            sender_cards = TradeOfferCard.objects.filter(
                trade_offer=trade_offer,
                side='sender'
            )
            receiver_cards = TradeOfferCard.objects.filter(
                trade_offer=trade_offer,
                side='receiver'
            )

            # Передаем карты отправителя получателю
            for trade_card in sender_cards:
                user_card = UserCard.objects.get(
                    user=trade_offer.sender,
                    card=trade_card.card
                )
                user_card.quantity -= trade_card.quantity
                if user_card.quantity <= 0:
                    user_card.delete()
                else:
                    user_card.save()

                receiver_card, _ = UserCard.objects.get_or_create(
                    user=trade_offer.receiver,
                    card=trade_card.card,
                    defaults={'quantity': 0}
                )
                receiver_card.quantity += trade_card.quantity
                receiver_card.save()

            # Передаем карты получателя отправителю
            for trade_card in receiver_cards:
                user_card = UserCard.objects.get(
                    user=trade_offer.receiver,
                    card=trade_card.card
                )
                user_card.quantity -= trade_card.quantity
                if user_card.quantity <= 0:
                    user_card.delete()
                else:
                    user_card.save()

                sender_card, _ = UserCard.objects.get_or_create(
                    user=trade_offer.sender,
                    card=trade_card.card,
                    defaults={'quantity': 0}
                )
                sender_card.quantity += trade_card.quantity
                sender_card.save()

            # УВЕДОМЛЕНИЕ: обмен успешно завершен для обоих участников
            sender_name = request.user.nickname or request.user.username
            send_websocket_notification(
                trade_offer.sender.id if request.user == trade_offer.receiver else trade_offer.receiver.id,
                'trade_response',
                f'Обмен #{trade_offer.id} успешно завершен!',
                sender_name,
                trade_id=trade_offer.id  # ← ИСПРАВЛЕНО
            )

            messages.success(request, 'Обмен успешно совершён!')
            return redirect('trade')

        elif action == 'decline':
            # ОТКЛОНЕНИЕ ТРЕЙДА
            trade_offer.status = 'declined'
            trade_offer.save()

            # УВЕДОМЛЕНИЕ: другой пользователь отклонил трейд
            sender_name = request.user.nickname or request.user.username

            if request.user == trade_offer.receiver:
                # Получатель отклонил - уведомляем отправителя
                send_websocket_notification(
                    trade_offer.sender.id,
                    'trade_declined',
                    f'Пользователь {sender_name} отклонил ваше предложение обмена #{trade_offer.id}',
                    sender_name,
                    trade_id=trade_offer.id  # ← ИСПРАВЛЕНО
                )
                messages.info(request, 'Вы отклонили предложение обмена')
            else:
                # Отправитель отклонил (при countered) - уведомляем получателя
                send_websocket_notification(
                    trade_offer.receiver.id,
                    'trade_declined',
                    f'Пользователь {sender_name} отклонил ваше ответное предложение',
                    sender_name,
                    trade_id=trade_offer.id  # ← ИСПРАВЛЕНО
                )
                messages.info(request, 'Вы отклонили ответное предложение')

            return redirect('trade')

        elif action == 'counter':
            # Ответный обмен
            selected_cards_str = request.POST.get('selected_cards', '')
            selected_cards_ids = [id.strip() for id in selected_cards_str.split(',') if id.strip()]

            if not selected_cards_ids:
                messages.error(request, 'Выберите карты для ответного обмена')
                return redirect('trade_detail', trade_id=trade_id)

            added_count = 0
            for card_id_str in selected_cards_ids:
                try:
                    card_id = int(card_id_str)
                    user_card = UserCard.objects.filter(
                        user=request.user,
                        card_id=card_id
                    ).first()

                    if user_card and user_card.quantity > 0:
                        TradeOfferCard.objects.create(
                            trade_offer=trade_offer,
                            card_id=card_id,
                            side='receiver',
                            quantity=1
                        )
                        added_count += 1
                except ValueError:
                    continue

            if added_count == 0:
                messages.error(request, 'Не удалось добавить карты для ответного обмена')
                return redirect('trade_detail', trade_id=trade_id)

            trade_offer.status = 'countered'
            trade_offer.save()

            # УВЕДОМЛЕНИЕ: пользователь ответил на трейд
            sender_name = request.user.nickname or request.user.username
            send_websocket_notification(
                trade_offer.sender.id,
                'trade_response',
                f'Пользователь {sender_name} ответил на ваше предложение обмена #{trade_offer.id}',
                sender_name,
                trade_id=trade_offer.id  # ← ИСПРАВЛЕНО
            )

            messages.success(request, 'Ответное предложение отправлено!')
            return redirect('trade')

    # Получаем карты в обмене
    sender_cards = TradeOfferCard.objects.filter(
        trade_offer=trade_offer,
        side='sender'
    ).select_related('card', 'card__rarity')

    receiver_cards = TradeOfferCard.objects.filter(
        trade_offer=trade_offer,
        side='receiver'
    ).select_related('card', 'card__rarity')

    # Для выбора карт в ответ
    user_cards = UserCard.objects.filter(
        user=request.user,
        quantity__gt=0
    ).select_related('card', 'card__rarity', 'card__release')

    # Поиск
    search_query = request.GET.get('search', '').strip()
    if search_query:
        search_lower = search_query.lower()
        all_user_cards = list(user_cards)
        filtered_cards = []

        for user_card in all_user_cards:
            title_lower = user_card.card.release.title.lower()
            title_match = search_lower in title_lower

            artists_match = False
            release_artists = ReleaseArtist.objects.filter(
                release=user_card.card.release
            ).select_related('artist')

            for ra in release_artists:
                artist_name_lower = ra.artist.name.lower()
                if search_lower in artist_name_lower:
                    artists_match = True
                    break

            if title_match or artists_match:
                filtered_cards.append(user_card)

        user_cards = filtered_cards

    # Фильтр по редкости
    rarity_filter = request.GET.get('rarity', '')
    if rarity_filter:
        user_cards = [uc for uc in user_cards if uc.card.rarity.name == rarity_filter]

    # Находим ID карт, которые уже участвуют в других активных обменах
    active_trades = TradeOffer.objects.filter(
        status__in=['pending', 'countered']
    ).filter(
        Q(sender=request.user) | Q(receiver=request.user)
    ).exclude(id=trade_offer.id)

    traded_card_ids = TradeOfferCard.objects.filter(
        trade_offer__in=active_trades
    ).values_list('card_id', flat=True).distinct()

    # Также исключаем карты, которые уже есть в текущем предложении (со стороны получателя)
    current_trade_card_ids = TradeOfferCard.objects.filter(
        trade_offer=trade_offer,
        side='receiver'
    ).values_list('card_id', flat=True)

    all_blocked_ids = set(list(traded_card_ids) + list(current_trade_card_ids))

    # Получаем ID уже выбранных карт из GET-параметров
    selected_ids_str = request.GET.get('selected', '')
    selected_ids = [id.strip() for id in selected_ids_str.split(',') if id.strip()]
    selected_ids = [int(id) for id in selected_ids if id.isdigit()]

    # Помечаем карты
    for user_card in user_cards:
        user_card.is_blocked = user_card.card.id in all_blocked_ids
        user_card.is_selected = user_card.card.id in selected_ids

    # Получаем все редкости для фильтра
    rarities = Rarity.objects.all()

    context = {
        'trade_offer': trade_offer,
        'sender_cards': sender_cards,
        'receiver_cards': receiver_cards,
        'user_cards': user_cards,
        'is_sender': request.user == trade_offer.sender,
        'is_receiver': request.user == trade_offer.receiver,
        'blocked_card_ids': list(all_blocked_ids),
        'search_query': search_query,
        'rarity_filter': rarity_filter,
        'selected_ids': selected_ids,
        'rarities': rarities,
    }
    return render(request, 'trade_detail.html', context)


@login_required
def shop_view(request):
    """Магазин эксклюзивных карт"""
    # Получаем все доступные карты в магазине
    shop_cards = ShopCard.objects.filter(
        is_available=True
    ).select_related('card', 'card__rarity', 'card__release')

    # Проверяем, есть ли у пользователя уже эти карты
    user_card_ids = UserCard.objects.filter(
        user=request.user
    ).values_list('card_id', flat=True)

    for shop_card in shop_cards:
        shop_card.is_owned = shop_card.card.id in user_card_ids

    # Обработка POST запросов
    if request.method == 'POST':
        # Покупка дополнительных попыток
        if 'buy_attempts' in request.POST:
            attempts_cost = 50  # Стоимость 10 попыток

            if request.user.notes_balance < attempts_cost:
                messages.error(request, f'Недостаточно нот! Нужно {attempts_cost}, у вас {request.user.notes_balance}')
                return redirect('shop')

            # Списываем ноты
            request.user.notes_balance -= attempts_cost
            # Добавляем 10 попыток
            request.user.extra_attempts += 10
            request.user.save()

            messages.success(request,
                             f'Вы приобрели 10 дополнительных попыток! У вас {request.user.extra_attempts} попыток.')
            return redirect('shop')

        # Покупка карты
        shop_card_id = request.POST.get('shop_card_id')
        try:
            shop_card = ShopCard.objects.get(id=shop_card_id, is_available=True)
            card = shop_card.card

            # Проверяем, есть ли уже карта у пользователя
            if UserCard.objects.filter(user=request.user, card=card).exists():
                messages.warning(request, 'Эта карта уже есть в вашей коллекции!')
                return redirect('shop')

            # Проверяем баланс
            if request.user.notes_balance < shop_card.price:
                messages.error(request,
                               f'Недостаточно нот! Нужно {shop_card.price}, у вас {request.user.notes_balance}')
                return redirect('shop')

            # Списываем ноты
            request.user.notes_balance -= shop_card.price
            request.user.save()

            # Добавляем карту в коллекцию
            UserCard.objects.create(
                user=request.user,
                card=card,
                quantity=1
            )

            messages.success(request, f'Вы успешно приобрели карту: {card.get_description()}!')
            return redirect('shop')

        except ShopCard.DoesNotExist:
            messages.error(request, 'Карта не найдена')
            return redirect('shop')

    context = {
        'shop_cards': shop_cards,
        'user_balance': request.user.notes_balance,
        'extra_attempts': request.user.extra_attempts,
    }
    return render(request, 'shop.html', context)


def apply_prize(user, prize_type, prize_value=0):
    """Применяет выигранный приз"""
    result = {'type': prize_type, 'message': ''}

    if prize_type == 'notes':
        user.notes_balance += prize_value
        user.save()
        result['message'] = f'Вы выиграли {prize_value} нот!'

    elif prize_type == 'attempts':
        # Добавляем дополнительные попытки
        user.extra_attempts += prize_value
        user.save()
        result['message'] = f'Вы выиграли {prize_value} дополнительных попыток!'

    elif prize_type == 'card_any':
        shop_card_ids = ShopCard.objects.filter(is_available=True).values_list('card_id', flat=True)
        cards = Card.objects.exclude(id__in=shop_card_ids)
        if cards.exists():
            card = random.choice(cards)
            user_card, _ = UserCard.objects.get_or_create(
                user=user,
                card=card,
                defaults={'quantity': 0}
            )
            user_card.quantity += 1
            user_card.save()

            notes_reward = card.rarity.notes_reward
            user.notes_balance += notes_reward
            user.save()

            result['message'] = f'Вы выиграли случайную карту: {card.get_description()}!'
            result['card'] = {
                'id': card.id,
                'description': card.get_description(),
                'image_url': card.card_image.url if card.card_image else None,
                'rarity': card.rarity.name,
                'rarity_emoji': card.rarity.emoji,
                'rarity_reward': notes_reward
            }
        else:
            user.notes_balance += 10
            user.save()
            result['message'] = 'Карт нет, выдано 10 нот!'

    elif prize_type == 'card_song':
        rarity = Rarity.objects.filter(name='Песня с альбома').first()
        if rarity:
            cards = Card.objects.filter(rarity=rarity)
            if cards.exists():
                card = random.choice(cards)
                user_card, _ = UserCard.objects.get_or_create(
                    user=user,
                    card=card,
                    defaults={'quantity': 0}
                )
                user_card.quantity += 1
                user_card.save()

                notes_reward = card.rarity.notes_reward
                user.notes_balance += notes_reward
                user.save()

                result['message'] = f'Вы выиграли карту с альбома: {card.get_description()}!'
                result['card'] = {
                    'id': card.id,
                    'description': card.get_description(),
                    'image_url': card.card_image.url if card.card_image else None,
                    'rarity': card.rarity.name,
                    'rarity_emoji': card.rarity.emoji,
                    'rarity_reward': notes_reward
                }
            else:
                user.notes_balance += 5
                user.save()
                result['message'] = 'Нет таких карт, выдано 5 нот!'
        else:
            user.notes_balance += 5
            user.save()
            result['message'] = 'Нет таких карт, выдано 5 нот!'

    elif prize_type == 'card_single':
        rarity = Rarity.objects.filter(name='Сингл').first()
        if rarity:
            cards = Card.objects.filter(rarity=rarity)
            if cards.exists():
                card = random.choice(cards)
                user_card, _ = UserCard.objects.get_or_create(
                    user=user,
                    card=card,
                    defaults={'quantity': 0}
                )
                user_card.quantity += 1
                user_card.save()

                notes_reward = card.rarity.notes_reward
                user.notes_balance += notes_reward
                user.save()

                result['message'] = f'Вы выиграли сингл: {card.get_description()}!'
                result['card'] = {
                    'id': card.id,
                    'description': card.get_description(),
                    'image_url': card.card_image.url if card.card_image else None,
                    'rarity': card.rarity.name,
                    'rarity_emoji': card.rarity.emoji,
                    'rarity_reward': notes_reward
                }
            else:
                user.notes_balance += 10
                user.save()
                result['message'] = 'Нет таких карт, выдано 10 нот!'
        else:
            user.notes_balance += 10
            user.save()
            result['message'] = 'Нет таких карт, выдано 10 нот!'

    elif prize_type == 'card_album':
        rarity = Rarity.objects.filter(name='Альбом').first()
        if rarity:
            cards = Card.objects.filter(rarity=rarity)
            if cards.exists():
                card = random.choice(cards)
                user_card, _ = UserCard.objects.get_or_create(
                    user=user,
                    card=card,
                    defaults={'quantity': 0}
                )
                user_card.quantity += 1
                user_card.save()

                notes_reward = card.rarity.notes_reward
                user.notes_balance += notes_reward
                user.save()

                result['message'] = f'Вы выиграли альбом: {card.get_description()}!'
                result['card'] = {
                    'id': card.id,
                    'description': card.get_description(),
                    'image_url': card.card_image.url if card.card_image else None,
                    'rarity': card.rarity.name,
                    'rarity_emoji': card.rarity.emoji,
                    'rarity_reward': notes_reward
                }
            else:
                user.notes_balance += 20
                user.save()
                result['message'] = 'Нет таких карт, выдано 20 нот!'
        else:
            user.notes_balance += 20
            user.save()
            result['message'] = 'Нет таких карт, выдано 20 нот!'

    return result


@login_required
def check_roulette_availability(request):
    """Проверяет, доступна ли рулетка"""
    can_spin = request.user.can_spin_roulette()
    seconds_left = request.user.seconds_until_roulette_spin() if not can_spin else 0

    return JsonResponse({
        'can_spin': can_spin,
        'seconds_left': seconds_left
    })


@login_required
def roulette_view(request):
    """Страница рулетки"""
    if request.method == 'POST':
        if not request.user.can_spin_roulette():
            return JsonResponse({'success': False, 'message': 'Рулетка еще не доступна'})

        prize_type = request.POST.get('prize_type')
        prize_value = request.POST.get('prize_value', 0)

        if not prize_type:
            return JsonResponse({'success': False, 'message': 'Не указан тип приза'})

        result = apply_prize(request.user, prize_type, int(prize_value))

        request.user.last_roulette_spin = timezone.now()
        request.user.save()

        seconds_left = request.user.seconds_until_roulette_spin()

        return JsonResponse({
            'success': True,
            'new_balance': request.user.notes_balance,
            'new_attempts': request.user.extra_attempts,
            'card_data': result.get('card'),
            'seconds_left': seconds_left
        })

    can_spin = request.user.can_spin_roulette()
    seconds_left = request.user.seconds_until_roulette_spin() if not can_spin else 0

    context = {
        'can_spin': can_spin,
        'seconds_left': seconds_left,
    }
    return render(request, 'roulette.html', context)


@login_required
def guess_game_view(request):
    """Главная страница игры 'Больше-меньше'"""
    # Проверяем активные игры пользователя
    active_game_as_creator = GuessGame.objects.filter(
        creator=request.user,
        status__in=['pending', 'active']
    ).first()

    active_game_as_opponent = GuessGame.objects.filter(
        opponent=request.user,
        status__in=['pending', 'active']
    ).first()

    has_active_game = active_game_as_creator or active_game_as_opponent

    # Входящие предложения
    received_games = GuessGame.objects.filter(
        opponent=request.user,
        status='pending'
    ).select_related('creator')

    # Исходящие предложения
    sent_games = GuessGame.objects.filter(
        creator=request.user,
        status='pending'
    ).select_related('opponent')

    context = {
        'has_active_game': has_active_game,
        'active_game': active_game_as_creator or active_game_as_opponent,
        'received_games': received_games,
        'sent_games': sent_games,
        'user_balance': request.user.notes_balance,
        'is_creator': bool(active_game_as_creator),
        'is_opponent': bool(active_game_as_opponent),
    }
    return render(request, 'guess_game.html', context)


@login_required
def create_guess_game(request):
    """Создание игры 'Больше-меньше'"""
    # Проверяем, нет ли уже активной игры
    has_active = GuessGame.objects.filter(
        status__in=['pending', 'active']
    ).filter(
        Q(creator=request.user) | Q(opponent=request.user)
    ).exists()

    if has_active:
        messages.error(request, 'У вас уже есть активная игра!')
        return redirect('guess_game')

    if request.method == 'POST':
        # Получаем данные
        opponent_username = request.POST.get('opponent')
        bet = request.POST.get('bet')
        hidden_number = request.POST.get('hidden_number')
        displayed_number = request.POST.get('displayed_number')

        # Проверяем ставку
        try:
            bet = int(bet)
            if bet < 10:
                messages.error(request, 'Минимальная ставка — 10 нот!')
                return redirect('guess_game')
            if bet > request.user.notes_balance:
                messages.error(request, f'У вас недостаточно нот! Нужно {bet}, у вас {request.user.notes_balance}')
                return redirect('guess_game')
        except (ValueError, TypeError):
            messages.error(request, 'Ставка должна быть числом!')
            return redirect('guess_game')

        # Проверяем загаданное число
        try:
            hidden_number = int(hidden_number)
            if hidden_number < 1 or hidden_number > 100:
                messages.error(request, 'Число должно быть от 1 до 100!')
                return redirect('guess_game')
        except (ValueError, TypeError):
            messages.error(request, 'Загаданное число должно быть числом!')
            return redirect('guess_game')

        # Проверяем число на экране
        try:
            displayed_number = int(displayed_number)
            if displayed_number < 2 or displayed_number > 99:
                messages.error(request, 'Число должно быть от 2 до 99!')
                return redirect('guess_game')
            if displayed_number == hidden_number:
                messages.error(request, 'Число на экране не должно совпадать с загаданным!')
                return redirect('guess_game')
        except (ValueError, TypeError):
            messages.error(request, 'Число на экране должно быть числом!')
            return redirect('guess_game')

        # Проверяем противника
        try:
            opponent = User.objects.get(username=opponent_username)
            if opponent == request.user:
                messages.error(request, 'Нельзя играть самим с собой!')
                return redirect('guess_game')
        except User.DoesNotExist:
            messages.error(request, 'Пользователь с таким логином не найден!')
            return redirect('guess_game')

        # Проверяем, нет ли у противника активной игры
        opponent_has_active = GuessGame.objects.filter(
            status__in=['pending', 'active']
        ).filter(
            Q(creator=opponent) | Q(opponent=opponent)
        ).exists()

        if opponent_has_active:
            messages.error(request, f'У игрока {opponent_username} уже есть активная игра!')
            return redirect('guess_game')

        # Создаем игру
        game = GuessGame.objects.create(
            creator=request.user,
            opponent=opponent,
            bet=bet,
            hidden_number=hidden_number,
            displayed_number=displayed_number,
            status='pending'
        )

        # Отправляем уведомление получателю
        sender_name = request.user.nickname or request.user.username
        send_websocket_notification(
            opponent.id,
            'guess_game_new',
            f'Вам пришло предложение сыграть в "Больше-Меньше" от {sender_name}',
            sender_name,
            game_id=game.id
        )

        messages.success(request, f'Игра отправлена игроку {opponent_username}!')
        return redirect('guess_game')

    # GET запрос — показываем форму создания игры
    context = {
        'user_balance': request.user.notes_balance,
    }
    return render(request, 'create_guess_game.html', context)


@login_required
def guess_game_detail(request, game_id):
    """Детали игры 'Больше-меньше'"""
    game = get_object_or_404(GuessGame, id=game_id)

    # Проверяем, что пользователь участвует в игре
    if request.user not in [game.creator, game.opponent]:
        messages.error(request, 'У вас нет доступа к этой игре')
        return redirect('guess_game')

    if request.method == 'POST':
        action = request.POST.get('action')

        if action == 'decline':
            # Отказ от игры
            game.status = 'declined'
            game.save()

            # Отправляем уведомление создателю об отклонении
            if request.user == game.opponent:
                sender_name = request.user.nickname or request.user.username
                send_websocket_notification(
                    game.creator.id,
                    'guess_game_declined',
                    f'Пользователь {sender_name} отклонил ваше предложение сыграть в "Больше-Меньше"',
                    sender_name,
                    game_id=game.id
                )

            messages.info(request, 'Вы отклонили предложение сыграть')
            return redirect('guess_game')

        elif action == 'accept':
            # Согласие на игру
            if request.user.notes_balance < game.bet:
                messages.error(request, f'У вас недостаточно нот! Нужно {game.bet}, у вас {request.user.notes_balance}')
                return redirect('guess_game_detail', game_id=game.id)

            game.status = 'active'
            game.save()

            context = {
                'game': game,
                'is_creator': request.user == game.creator,
                'is_opponent': request.user == game.opponent,
                'user_balance': request.user.notes_balance,
                'displayed_number': game.displayed_number,
            }
            return render(request, 'guess_game_detail.html', context)

        elif action == 'make_choice':
            # Игрок делает выбор
            choice = request.POST.get('choice')
            if choice not in ['higher', 'lower']:
                messages.error(request, 'Неверный выбор!')
                return redirect('guess_game_detail', game_id=game.id)

            game.opponent_choice = choice
            game.status = 'completed'

            # Определяем победителя
            winner = game.check_winner()
            game.winner = winner
            game.save()

            # Начисляем/списываем ноты
            creator_name = game.creator.nickname or game.creator.username
            opponent_name = game.opponent.nickname or game.opponent.username

            if winner == game.opponent:
                # Противник выиграл
                game.creator.notes_balance -= game.bet
                game.creator.save()
                game.opponent.notes_balance += game.bet
                game.opponent.save()
                creator_result = f'Вы проиграли {game.bet} нот!'
                opponent_result = f'Вы выиграли {game.bet} нот!'
            elif winner == game.creator:
                # Создатель выиграл
                game.opponent.notes_balance -= game.bet
                game.opponent.save()
                game.creator.notes_balance += game.bet
                game.creator.save()
                creator_result = f'Вы выиграли {game.bet} нот!'
                opponent_result = f'Вы проиграли {game.bet} нот!'
            else:
                # Ничья (если таковая возможна)
                creator_result = 'Ничья!'
                opponent_result = 'Ничья!'

            # Отправляем уведомление создателю о результате
            send_websocket_notification(
                game.creator.id,
                'guess_game_result',
                f'{creator_result} в игре "Больше-Меньше" против {opponent_name}',
                opponent_name,
                game_id=game.id
            )

            # Отправляем уведомление получателю о результате
            send_websocket_notification(
                game.opponent.id,
                'guess_game_result',
                f'{opponent_result} в игре "Больше-Меньше" против {creator_name}',
                creator_name,
                game_id=game.id
            )

            messages.success(request, 'Игра завершена!')
            return redirect('guess_game_result', game_id=game.id)

    # GET запрос - показываем детали
    context = {
        'game': game,
        'is_creator': request.user == game.creator,
        'is_opponent': request.user == game.opponent,
        'user_balance': request.user.notes_balance,
        'displayed_number': game.displayed_number,
    }

    # Добавляем is_winner для завершённых игр
    if game.status == 'completed':
        context['is_winner'] = (game.winner == request.user)
    else:
        context['is_winner'] = None

    return render(request, 'guess_game_detail.html', context)


@login_required
def guess_game_result(request, game_id):
    """Результат игры 'Больше-меньше'"""
    game = get_object_or_404(GuessGame, id=game_id)

    if request.user not in [game.creator, game.opponent]:
        messages.error(request, 'У вас нет доступа к этой игре')
        return redirect('guess_game')

    is_winner = (game.winner == request.user)

    # Для получателя показываем его выбор
    if request.user == game.opponent:
        choice = game.opponent_choice
    else:
        # Для создателя показываем выбор противника
        choice = game.opponent_choice

    if is_winner:
        result_message = f'Вы выиграли {game.bet * 2} нот!'
    else:
        result_message = f'Вы проиграли {game.bet} нот!'

    context = {
        'game': game,
        'is_winner': is_winner,
        'result_message': result_message,
        'hidden_number': game.hidden_number,
        'displayed_number': game.displayed_number,
        'choice': choice,
    }
    return render(request, 'guess_game_result.html', context)