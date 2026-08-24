import json
from channels.generic.websocket import AsyncWebsocketConsumer


class TradeConsumer(AsyncWebsocketConsumer):
    async def connect(self):
        self.user_id = self.scope['url_route']['kwargs']['user_id']
        self.room_group_name = f'trade_{self.user_id}'

        if self.scope['user'].is_authenticated and str(self.scope['user'].id) == self.user_id:
            await self.channel_layer.group_add(
                self.room_group_name,
                self.channel_name
            )
            await self.accept()
            print(f"✅ WebSocket подключен для пользователя {self.user_id}")
        else:
            await self.close()

    async def disconnect(self, close_code):
        await self.channel_layer.group_discard(
            self.room_group_name,
            self.channel_name
        )
        print(f"❌ WebSocket отключен для пользователя {self.user_id}")

    async def receive(self, text_data):
        pass

    # Уведомление о новом трейде
    async def trade_notification(self, event):
        await self.send(text_data=json.dumps({
            'type': 'new_trade',
            'message': event.get('message', ''),
            'sender': event.get('sender', ''),
            'trade_id': event.get('trade_id', None)  # ИСПРАВЛЕНО: используем .get() чтобы избежать KeyError
        }))

    # Уведомление об ответе на трейд
    async def trade_response(self, event):
        await self.send(text_data=json.dumps({
            'type': 'trade_response',
            'message': event.get('message', ''),
            'sender': event.get('sender', ''),
            'trade_id': event.get('trade_id', None)
        }))

    # Уведомление об отклонении трейда
    async def trade_declined(self, event):
        await self.send(text_data=json.dumps({
            'type': 'trade_declined',
            'message': event.get('message', ''),
            'sender': event.get('sender', ''),
            'trade_id': event.get('trade_id', None)
        }))

    # Уведомление о новой игре "Больше-меньше"
    async def guess_game_new(self, event):
        await self.send(text_data=json.dumps({
            'type': 'guess_game_new',
            'message': event.get('message', ''),
            'sender': event.get('sender', ''),
            'game_id': event.get('game_id', None)
        }))

    # Уведомление об отклонении игры "Больше-меньше"
    async def guess_game_declined(self, event):
        await self.send(text_data=json.dumps({
            'type': 'guess_game_declined',
            'message': event.get('message', ''),
            'sender': event.get('sender', ''),
            'game_id': event.get('game_id', None)
        }))

    # Уведомление о результате игры "Больше-меньше"
    async def guess_game_result(self, event):
        await self.send(text_data=json.dumps({
            'type': 'guess_game_result',
            'message': event.get('message', ''),
            'sender': event.get('sender', ''),
            'game_id': event.get('game_id', None)
        }))