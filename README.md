# PockerKursk - Telegram Mini App

Мини-приложение для Telegram покерного клуба PockerKursk с бэкендом на Python.

## 📋 Структура проекта

```
PockerKursk/
├── index.html          # Главный файл приложения
├── app.js              # JavaScript логика и роутинг
├── styles/             # CSS файлы для каждой страницы
│   ├── common.css      # Общие стили
│   ├── home.css
│   ├── rating.css
│   ├── about.css
│   ├── qa.css
│   ├── profile.css
│   ├── agreement.css
│   └── tournament-detail.css
├── pages/               # Отдельные HTML страницы
│   ├── agreement.html
│   ├── home.html
│   ├── rating.html
│   ├── about.html
│   ├── qa.html
│   ├── profile.html
│   └── tournament-detail.html
├── backend/             # Python бэкенд
│   ├── main.py         # FastAPI приложение
│   ├── bot/            # Telegram бот
│   │   ├── __init__.py
│   │   ├── main.py     # Точка входа бота
│   │   └── handlers.py # Обработчики команд
│   └── requirements.txt
├── admin/               # Админ-панель
│   └── admin.html
└── admin_password_hash.txt  # Хеш пароля админа
```

## 🚀 Установка и запуск

### 1. Установка зависимостей бэкенда

```bash
cd backend
pip install -r requirements.txt
```

### 2. Настройка переменных окружения

Создайте файл `backend/.env`:
```env
BOT_TOKEN=ваш_токен_бота
MINI_APP_URL=https://pokerkursk.ru
```

### 3. Настройка пароля админки

```bash
cd backend
python hash_password.py ваш_надежный_пароль
```

Файл `admin_password_hash.txt` будет создан автоматически.

### 4. Запуск бэкенда

```bash
cd backend
python main.py
```

Бэкенд будет доступен на `http://localhost:8000`

### 5. Запуск Telegram бота

```bash
cd backend/bot
python main.py
```

### 6. Открытие админки

Откройте `admin/admin.html` в браузере и войдите с паролем.

## 📱 API Endpoints

### Публичные API

- `GET /api/tournaments/upcoming` - Получить ближайший турнир
- `GET /api/tournaments/{id}` - Получить детали турнира
- `POST /api/tournaments/{id}/register` - Зарегистрироваться на турнир
- `GET /api/leaderboard` - Получить рейтинг игроков

### Админ API

- `POST /admin/login` - Вход в админку
- `GET /admin/tournaments` - Список всех турниров
- `POST /admin/tournaments` - Создать турнир
- `DELETE /admin/tournaments/{id}` - Удалить турнир

## 🗄️ База данных

Используется SQLite. База данных создается автоматически при первом запуске в файле `backend/pokerkursk.db`

### Таблицы:

- `tournaments` - Турниры
- `players` - Игроки
- `registrations` - Регистрации на турниры

## 🔧 Настройка

API URL настроен для продакшена: `https://pokerkursk.ru/api`

Для локальной разработки измените `API_URL` в `app.js` на `http://localhost:8000/api`

## 🔐 Безопасность

### Хеширование пароля админа

Пароль админа хранится в виде хеша в файле `admin_password_hash.txt`. Для создания или смены пароля:

```bash
cd backend
python hash_password.py новый_пароль
```

### Rate Limiting

Защита от злоупотреблений API:

- **Вход в админку:** 5 попыток в минуту
- **Публичные API:** 30 запросов в минуту
- **Регистрация на турнир:** 10 регистраций в минуту
- **Админ операции:** 20-60 операций в минуту

При превышении лимита вернется ошибка 429 (Too Many Requests).

### CORS

Разрешены запросы только с:
- `https://pokerkursk.ru`
- `https://www.pokerkursk.ru`
- `http://localhost:8080` (разработка)
- `http://127.0.0.1:8080` (разработка)

### Проверка initData от Telegram

**Важно:** В продакшене рекомендуется проверять подпись данных от Telegram для предотвращения подделки user_id. См. документацию Telegram: https://core.telegram.org/bots/webapps#validating-data-received-via-the-mini-app

### Чеклист безопасности:

- [x] Хеширование пароля админа
- [x] Rate limiting
- [x] CORS ограничен
- [x] XSS защита
- [x] Валидация входных данных
- [x] Токены с истечением
- [ ] Проверка initData (опционально, рекомендуется для продакшена)

## 🚀 Развертывание на продакшен сервере

Подробная инструкция по развертыванию на VPS (Ubuntu 24 + Nginx) находится в файле [DEPLOYMENT.md](DEPLOYMENT.md)

**Быстрый старт:**
1. Загрузите проект на сервер
2. Следуйте инструкциям в `DEPLOYMENT.md`
3. Используйте `PRODUCTION_CHECKLIST.md` для проверки готовности

## 📝 Примечания

- Каждая страница имеет свой CSS файл в папке `styles/`
- Пароль админки настраивается через `backend/hash_password.py`
- База данных создается автоматически при первом запуске
- Каждая страница доступна по своему URL:
  - `/` или `/home` - главная страница
  - `/rating` - рейтинг
  - `/about` - о клубе
  - `/qa` - Q&A
  - `/profile` - профиль
  - `/agreement` - соглашение
  - `/tournament-detail` - детали турнира