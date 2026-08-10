# BANKAI MLBB Rank Bot

Готовый Discord-бот для автоматической выдачи Discord-роли по реальному рангу Mobile Legends.

## Что умеет

- `/setup` — создаёт роли:
  - Warrior
  - Elite
  - Master
  - Grandmaster
  - Epic
  - Legend
  - Mythic
  - Mythical Honor
  - Mythical Glory
  - Mythical Immortal
- `/link player_id zone_id` — проверяет MLBB-профиль, сохраняет привязку и выдаёт роль.
- `/rank` — повторно проверяет ранг и синхронизирует роль.
- `/unlink` — отвязывает аккаунт и снимает MLBB-роль.
- Автоматически перепроверяет привязанные аккаунты каждые 6 часов.

## Важный момент

Для получения реального ранга используется MLBB Player Intelligence API от Jebray. По их текущей документации API требует ключ и активную подписку; пример запроса — `POST /tools/check` с `player_id` и необязательным `zone_id`.

Сайт документации:
https://api.jebray.com/tools/docs

## Установка на Windows

1. Создай Discord Application/Bot в Discord Developer Portal и скопируй Bot Token.
2. Получи API key Jebray.
3. Скопируй `.env.example` в `.env`.
4. В `.env` вставь:
   - `DISCORD_TOKEN=...`
   - `MLBB_API_KEY=...`
5. Запусти `run_windows.bat`.
6. Добавь бота на свой сервер с правами:
   - View Channels
   - Send Messages
   - Embed Links
   - Manage Roles
   - Read Message History
7. В Discord введи `/setup`.
8. В **Настройки сервера → Роли** подними роль бота выше всех ролей Warrior/Elite/... .
9. Пользователь вводит:
   `/link 178200793 6077`

## Безопасность

Никому не отправляй Discord Bot Token или MLBB API Key. Если токен случайно попал в чат/скрин — сразу перевыпусти его.
