# Чеклист готовности к продакшену

## ✅ Перед развертыванием

### Файлы проекта
- [ ] Удалены все тестовые файлы (test.html, start_admin_server.bat)
- [ ] Удалена лишняя документация (CORS_FIX.md, SECURITY_FIXES.md и т.д.)
- [ ] Все файлы проекта загружены на сервер

### Конфигурация
- [ ] API URL в `app.js` настроен на `https://pokerkursk.ru/api`
- [ ] API URL в `admin/admin.html` настроен на `https://pokerkursk.ru/api` и `/admin`
- [ ] Название проекта изменено на "PockerKursk" во всех файлах
- [ ] База данных будет создана с именем `pokerkursk.db` (не checkcheck.db)
- [ ] CORS настроен только для продакшен доменов
- [ ] Переменная `DEVELOPMENT` не установлена (по умолчанию false)

### Безопасность
- [ ] Пароль админа будет настроен через `hash_password.py`
- [ ] Файл `admin_password_hash.txt` будет иметь права 600
- [ ] База данных будет иметь правильные права доступа
- [ ] SSL сертификат будет настроен (Let's Encrypt)

### Сервер
- [ ] Ubuntu 24.04 установлен и обновлен
- [ ] Python 3, pip, venv установлены
- [ ] Nginx установлен и настроен
- [ ] Certbot установлен для SSL
- [ ] Файрвол настроен (порты 22, 80, 443 открыты)
- [ ] Systemd сервис настроен для автозапуска

## ✅ После развертывания

### Проверка работы
- [ ] Главная страница открывается: `https://pokerkursk.ru`
- [ ] API отвечает: `curl https://pokerkursk.ru/api/tournaments/upcoming`
- [ ] Админ-панель открывается: `https://pokerkursk.ru/admin/admin.html`
- [ ] Можно войти в админ-панель с паролем
- [ ] HTTPS работает (зеленый замочек в браузере)
- [ ] CORS работает (нет ошибок в консоли браузера)

### Проверка сервисов
- [ ] Бэкенд запущен: `sudo systemctl status pokerkursk-backend`
- [ ] Nginx запущен: `sudo systemctl status nginx`
- [ ] Бэкенд перезапускается автоматически при сбоях
- [ ] Логи доступны и читаемы

### Безопасность
- [ ] SSL сертификат действителен
- [ ] Автообновление SSL настроено
- [ ] Пароль админа надежный
- [ ] Права доступа к файлам правильные
- [ ] Резервное копирование настроено

## 📝 Полезные команды для проверки

```bash
# Статус сервисов
sudo systemctl status pokerkursk-backend
sudo systemctl status nginx

# Логи
sudo journalctl -u pokerkursk-backend -f
sudo tail -f /var/log/nginx/pokerkursk-error.log

# Проверка API
curl https://pokerkursk.ru/api/tournaments/upcoming

# Проверка SSL
sudo certbot certificates

# Проверка портов
sudo netstat -tlnp | grep -E '8000|80|443'
```
