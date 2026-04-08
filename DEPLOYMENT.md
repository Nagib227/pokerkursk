# Инструкция по развертыванию PockerKursk на VPS (Ubuntu 24 + Nginx)

## 📋 Предварительные требования

- VPS сервер с Ubuntu 24.04
- Доменное имя (pokerkursk.ru), настроенное на IP сервера (A-запись)
- Доступ по SSH с правами root или sudo
- Минимум 1GB RAM, 10GB диска

## ✅ Проверка готовности к продакшену

Перед развертыванием убедитесь, что:

- ✅ Все файлы проекта загружены на сервер
- ✅ API URL в `app.js` настроен на `https://pokerkursk.ru/api`
- ✅ Название проекта изменено на "PockerKursk" во всех файлах
- ✅ База данных будет создана с именем `pokerkursk.db`
- ✅ CORS настроен только для продакшен доменов (DEVELOPMENT=false)
- ✅ Пароль админа будет настроен через `hash_password.py`

## 🚀 Шаг 1: Подготовка сервера

### 1.1 Обновление системы

```bash
sudo apt update && sudo apt upgrade -y
```

### 1.2 Установка необходимых пакетов

```bash
sudo apt install -y python3 python3-pip python3-venv nginx certbot python3-certbot-nginx git
```

## 📦 Шаг 2: Развертывание приложения

### 2.1 Создание пользователя для приложения (опционально, но рекомендуется)

```bash
sudo adduser --disabled-password --gecos "" pokerkursk
sudo su - pokerkursk
```

### 2.2 Загрузка проекта на сервер

**Вариант 1: Через Git (рекомендуется)**

```bash
# Если проект в Git репозитории
sudo -u pokerkursk git clone <your-repo-url> /home/pokerkursk/pokerkursk
cd /home/pokerkursk/pokerkursk
```

**Вариант 2: Через SCP (с локального компьютера)**

На вашем локальном компьютере выполните:

```bash
# Создайте архив проекта (исключая ненужные файлы)
tar -czf pokerkursk.tar.gz \
  --exclude='.git' \
  --exclude='venv' \
  --exclude='__pycache__' \
  --exclude='*.db' \
  --exclude='admin_password*.txt' \
  --exclude='.env' \
  .

# Загрузите на сервер
scp pokerkursk.tar.gz user@your-server-ip:/tmp/

# На сервере распакуйте
ssh user@your-server-ip
sudo mkdir -p /home/pokerkursk/pokerkursk
sudo tar -xzf /tmp/pokerkursk.tar.gz -C /home/pokerkursk/pokerkursk
sudo chown -R pokerkursk:pokerkursk /home/pokerkursk/pokerkursk
```

**Вариант 3: Через SFTP (FileZilla, WinSCP и т.д.)**

Загрузите все файлы проекта в `/home/pokerkursk/pokerkursk/`, исключая:
- `.git/`
- `venv/`
- `__pycache__/`
- `*.db`
- `admin_password*.txt`
- `.env`

### 2.3 Настройка Python окружения

```bash
# Переключитесь на пользователя pokerkursk
sudo su - pokerkursk
cd /home/pokerkursk/pokerkursk/backend

# Создайте виртуальное окружение
python3 -m venv venv

# Активируйте окружение
source venv/bin/activate

# Обновите pip
pip install --upgrade pip

# Установите зависимости
pip install -r requirements.txt

# Проверьте установку
pip list

# Выйдите из окружения
deactivate
exit  # Вернуться к root/sudo пользователю
```

### 2.4 Настройка пароля админа

**ВАЖНО:** Используйте надежный пароль!

```bash
sudo su - pokerkursk
cd /home/pokerkursk/pokerkursk/backend
source venv/bin/activate
python3 hash_password.py ваш_надежный_пароль
deactivate
exit
```

Это создаст файл `admin_password_hash.txt` в директории `backend/`.

**Проверьте права доступа:**
```bash
sudo chmod 600 /home/pokerkursk/pokerkursk/backend/admin_password_hash.txt
sudo chown pokerkursk:pokerkursk /home/pokerkursk/pokerkursk/backend/admin_password_hash.txt
```

## ⚙️ Шаг 3: Настройка systemd сервиса для бэкенда

### 3.1 Создание systemd unit файла

**Вариант 1: Использовать готовый файл из проекта**

Если вы загрузили проект с файлом `systemd/pokerkursk-backend.service`:

```bash
sudo cp /home/pokerkursk/pokerkursk/systemd/pokerkursk-backend.service /etc/systemd/system/
```

**Вариант 2: Создать вручную**

```bash
sudo nano /etc/systemd/system/pokerkursk-backend.service
```

Вставьте следующее содержимое:

```ini
[Unit]
Description=PockerKursk Backend API
After=network.target

[Service]
Type=simple
User=pokerkursk
WorkingDirectory=/home/pokerkursk/pokerkursk/backend
Environment="PATH=/home/pokerkursk/pokerkursk/backend/venv/bin"
ExecStart=/home/pokerkursk/pokerkursk/backend/venv/bin/uvicorn main:app --host 127.0.0.1 --port 8000
Restart=always
RestartSec=10

[Install]
WantedBy=multi-user.target
```

### 3.2 Запуск сервиса

```bash
# Перезагрузите конфигурацию systemd
sudo systemctl daemon-reload

# Включите автозапуск при загрузке системы
sudo systemctl enable pokerkursk-backend

# Запустите сервис
sudo systemctl start pokerkursk-backend

# Проверьте статус (должен быть "active (running)")
sudo systemctl status pokerkursk-backend

# Если есть ошибки, посмотрите логи
sudo journalctl -u pokerkursk-backend -n 50
```

**Ожидаемый вывод статуса:**
```
● pokerkursk-backend.service - PockerKursk Backend API
     Loaded: loaded (/etc/systemd/system/pokerkursk-backend.service; enabled)
     Active: active (running) since ...
```

### 3.3 Проверка работы бэкенда

```bash
# Проверьте, что API отвечает
curl http://localhost:8000/api/tournaments/upcoming

# Должен вернуться JSON или ошибку 404 (если нет турниров) - это нормально
```

## 🌐 Шаг 4: Настройка Nginx

### 4.1 Создание конфигурации Nginx

**Вариант 1: Использовать готовый файл из проекта**

Если вы загрузили проект с файлом `nginx/pokerkursk.conf`:

```bash
sudo cp /home/pokerkursk/pokerkursk/nginx/pokerkursk.conf /etc/nginx/sites-available/pokerkursk
```

**Вариант 2: Создать вручную**

```bash
sudo nano /etc/nginx/sites-available/pokerkursk
```

Вставьте следующую конфигурацию:

```nginx
server {
    listen 80;
    server_name pokerkursk.ru www.pokerkursk.ru;

    # Логи
    access_log /var/log/nginx/pokerkursk-access.log;
    error_log /var/log/nginx/pokerkursk-error.log;

    # Статические файлы фронтенда
    root /home/pokerkursk/pokerkursk;
    index index.html;

    # Основное приложение
    location / {
        try_files $uri $uri/ /index.html;
    }

    # API бэкенда
    location /api/ {
        proxy_pass http://127.0.0.1:8000;
        proxy_http_version 1.1;
        proxy_set_header Upgrade $http_upgrade;
        proxy_set_header Connection 'upgrade';
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto $scheme;
        proxy_cache_bypass $http_upgrade;
    }

    # Админ API
    location /admin/ {
        proxy_pass http://127.0.0.1:8000;
        proxy_http_version 1.1;
        proxy_set_header Upgrade $http_upgrade;
        proxy_set_header Connection 'upgrade';
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto $scheme;
        proxy_cache_bypass $http_upgrade;
    }

    # Статические файлы
    location ~* \.(js|css|png|jpg|jpeg|gif|ico|svg|woff|woff2|ttf|eot)$ {
        expires 1y;
        add_header Cache-Control "public, immutable";
    }

    # Безопасность
    add_header X-Frame-Options "SAMEORIGIN" always;
    add_header X-Content-Type-Options "nosniff" always;
    add_header X-XSS-Protection "1; mode=block" always;
}
```

### 4.2 Активация конфигурации

```bash
# Создайте символическую ссылку
sudo ln -s /etc/nginx/sites-available/pokerkursk /etc/nginx/sites-enabled/

# Удалите дефолтную конфигурацию (если есть)
sudo rm -f /etc/nginx/sites-enabled/default

# Проверьте конфигурацию на ошибки
sudo nginx -t

# Если проверка прошла успешно, перезагрузите Nginx
sudo systemctl reload nginx

# Проверьте статус Nginx
sudo systemctl status nginx
```

**Если nginx -t выдает ошибки:**
- Проверьте синтаксис конфигурации
- Убедитесь, что все пути указаны правильно
- Проверьте права доступа к директориям

### 4.3 Настройка прав доступа

```bash
sudo chown -R pokerkursk:pokerkursk /home/pokerkursk/pokerkursk
sudo chmod -R 755 /home/pokerkursk/pokerkursk
```

## 🔒 Шаг 5: Настройка SSL (Let's Encrypt)

### 5.1 Подготовка к получению SSL сертификата

**ВАЖНО:** Перед получением SSL сертификата убедитесь, что:
- Доменное имя (pokerkursk.ru) указывает на IP вашего сервера
- Порты 80 и 443 открыты в файрволе
- Nginx работает и доступен по HTTP

Проверьте DNS:
```bash
# На вашем локальном компьютере
nslookup pokerkursk.ru
# Должен вернуть IP вашего сервера
```

### 5.2 Получение SSL сертификата

```bash
sudo certbot --nginx -d pokerkursk.ru -d www.pokerkursk.ru
```

Следуйте инструкциям:
1. Введите email для уведомлений о истечении сертификата
2. Согласитесь с условиями использования
3. Выберите, перенаправлять ли HTTP на HTTPS (рекомендуется: 2 - Redirect)

Certbot автоматически:
- Получит сертификат от Let's Encrypt
- Обновит конфигурацию Nginx для использования HTTPS
- Настроит автоматическое обновление сертификата

### 5.2 Автоматическое обновление сертификата

Certbot автоматически настроит cron для обновления сертификатов. Проверить можно командой:

```bash
sudo certbot renew --dry-run
```

## 🔧 Шаг 6: Настройка файрвола (если используется UFW)

```bash
sudo ufw allow 22/tcp    # SSH
sudo ufw allow 80/tcp    # HTTP
sudo ufw allow 443/tcp   # HTTPS
sudo ufw enable
```

## ✅ Шаг 7: Проверка работы

### 7.1 Проверка бэкенда (локально)

```bash
# Проверка API
curl http://localhost:8000/api/tournaments/upcoming

# Проверка админ API (должна вернуть 401 без токена)
curl http://localhost:8000/admin/tournaments
```

### 7.2 Проверка через браузер

Откройте в браузере:
- `https://pokerkursk.ru` - главная страница приложения
- `https://pokerkursk.ru/admin/admin.html` - админ-панель

**Что проверить:**
1. ✅ Страница загружается без ошибок
2. ✅ API запросы работают (откройте DevTools → Network)
3. ✅ Админ-панель открывается и можно войти
4. ✅ HTTPS работает (зеленый замочек в браузере)

### 7.3 Проверка через curl (с сервера)

```bash
# Проверка через Nginx
curl https://pokerkursk.ru/api/tournaments/upcoming

# Проверка статических файлов
curl -I https://pokerkursk.ru/index.html
```

## 📝 Шаг 8: Полезные команды

### Просмотр логов бэкенда

```bash
sudo journalctl -u pokerkursk-backend -f
```

### Перезапуск бэкенда

```bash
sudo systemctl restart pokerkursk-backend
```

### Перезапуск Nginx

```bash
sudo systemctl restart nginx
```

### Просмотр логов Nginx

```bash
sudo tail -f /var/log/nginx/pokerkursk-access.log
sudo tail -f /var/log/nginx/pokerkursk-error.log
```

## 🔄 Обновление приложения

```bash
cd /home/pokerkursk/pokerkursk
# Обновите код (git pull или загрузите новые файлы)
cd backend
source venv/bin/activate
pip install -r requirements.txt  # Если обновились зависимости
sudo systemctl restart pokerkursk-backend
```

## 🗄️ Резервное копирование базы данных

База данных находится в `/home/pokerkursk/pokerkursk/backend/pokerkursk.db`

Создайте скрипт для резервного копирования:

```bash
sudo nano /home/pokerkursk/backup-db.sh
```

```bash
#!/bin/bash
BACKUP_DIR="/home/pokerkursk/backups"
DB_PATH="/home/pokerkursk/pokerkursk/backend/pokerkursk.db"
DATE=$(date +%Y%m%d_%H%M%S)

mkdir -p $BACKUP_DIR
cp $DB_PATH "$BACKUP_DIR/pokerkursk_$DATE.db"
# Удалить старые бэкапы (старше 7 дней)
find $BACKUP_DIR -name "pokerkursk_*.db" -mtime +7 -delete
```

```bash
chmod +x /home/pokerkursk/backup-db.sh
```

Добавьте в crontab для ежедневного бэкапа:

```bash
crontab -e
# Добавьте строку:
0 2 * * * /home/pokerkursk/backup-db.sh
```

## ⚠️ Важные замечания

### Безопасность

1. **Пароль админа**: Убедитесь, что файл `admin_password_hash.txt` имеет права 600:
   ```bash
   sudo chmod 600 /home/pokerkursk/pokerkursk/backend/admin_password_hash.txt
   ```

2. **База данных**: Ограничьте доступ к базе данных:
   ```bash
   sudo chmod 600 /home/pokerkursk/pokerkursk/backend/pokerkursk.db
   ```

3. **Переменные окружения**: Если нужно, создайте файл `.env` в директории `backend/`:
   ```bash
   sudo nano /home/pokerkursk/pokerkursk/backend/.env
   # Добавьте переменные, например:
   # DEVELOPMENT=false
   ```

4. **SSH ключи**: Используйте SSH ключи вместо паролей для доступа к серверу

5. **Регулярные обновления**: Обновляйте систему регулярно:
   ```bash
   sudo apt update && sudo apt upgrade -y
   ```

### Мониторинг

1. **Логи**: Регулярно проверяйте логи на наличие ошибок
2. **Дисковое пространство**: Следите за использованием диска
3. **Нагрузка**: Мониторьте использование CPU и RAM

### Резервное копирование

Настройте автоматическое резервное копирование базы данных (см. раздел выше)

## 🆘 Решение проблем

### Бэкенд не запускается

```bash
# Проверьте логи
sudo journalctl -u pokerkursk-backend -n 100

# Проверьте права доступа
ls -la /home/pokerkursk/pokerkursk/backend/

# Проверьте, что порт 8000 свободен
sudo netstat -tlnp | grep 8000
```

### Nginx выдает ошибки

```bash
# Проверьте конфигурацию
sudo nginx -t

# Проверьте логи ошибок
sudo tail -f /var/log/nginx/pokerkursk-error.log

# Проверьте права доступа к файлам
ls -la /home/pokerkursk/pokerkursk/
```

### SSL сертификат не получается

- Убедитесь, что домен указывает на правильный IP
- Проверьте, что порты 80 и 443 открыты
- Убедитесь, что Nginx работает и доступен по HTTP

### API не отвечает

- Проверьте, что бэкенд запущен: `sudo systemctl status pokerkursk-backend`
- Проверьте логи бэкенда
- Проверьте конфигурацию Nginx для `/api/`
- Убедитесь, что CORS настроен правильно

### «attempt to write a readonly database» (ошибка 500 при регистрации)

SQLite не может записать в БД или создать вспомогательные файлы (-journal, -wal) в каталоге. Сделайте:

1. **Владелец — пользователь сервиса (`pokerkursk`):**
   ```bash
   sudo chown -R pokerkursk:pokerkursk /home/pokerkursk/pokerkursk/backend
   ```
   Важно: каталог `backend/` должен быть доступен на запись, т.к. SQLite создаёт в нём журналы.

2. **Права на файл БД** (владелец — `pokerkursk`, запись обязательна):
   ```bash
   sudo chmod 600 /home/pokerkursk/pokerkursk/backend/pokerkursk.db
   ```

3. **Если БД в другом каталоге** — задайте путь в systemd и перезапустите:
   ```bash
   sudo nano /etc/systemd/system/pokerkursk-backend.service
   # В [Service] добавьте:
   Environment="POCKERKURSK_DB=/var/lib/pokerkursk/pokerkursk.db"
   ```
   Создайте каталог и дайте права:
   ```bash
   sudo mkdir -p /var/lib/pokerkursk
   sudo chown pokerkursk:pokerkursk /var/lib/pokerkursk
   sudo systemctl daemon-reload && sudo systemctl restart pokerkursk-backend
   ```
