// Инициализация Telegram Web App
const API_URL = 'https://pokerkursk.ru/api'; // Production API URL

// Секрет для ссылки сброса подписания соглашения. Ссылка: https://ваш-домен/?reset_agreement=ОТСЮДА
const RESET_AGREEMENT_SECRET = 'pk_reset_2025';

// Скрыть индикатор загрузки
function hideLoadingIndicator() {
    const loader = document.getElementById('loading-indicator');
    if (loader) {
        loader.style.display = 'none';
    }
}

// Показать индикатор загрузки
function showLoadingIndicator() {
    const loader = document.getElementById('loading-indicator');
    if (loader) {
        loader.style.display = 'flex';
    }
}

// Безопасное получение Telegram WebApp API
function getTelegramWebApp() {
    if (typeof window !== 'undefined' && window.Telegram && window.Telegram.WebApp) {
        return window.Telegram.WebApp;
    }
    return null;
}

// Инициализация Telegram WebApp (безопасно)
function initTelegramWebApp() {
    const tg = getTelegramWebApp();
    if (tg) {
        try {
            // ВАЖНО: ready() должен вызываться ПЕРВЫМ перед всеми другими методами
            // Это подготавливает API к работе
            tg.ready();
            
            // После ready() можно безопасно вызывать другие методы
            tg.expand();
            tg.setHeaderColor('#1a1a1a');
            tg.setBackgroundColor('#1a1a1a');
            
            // Класс для отступа 120px под TG WebView
            if (document.body) document.body.classList.add('tg-webview');
            
            // Скрыть индикатор загрузки Telegram (если есть)
            if (tg.MainButton) {
                tg.MainButton.hide();
            }
            
            console.log('Telegram WebApp initialized successfully');
        } catch (error) {
            console.warn('Telegram WebApp API error:', error);
        }
    } else {
        // Если Telegram API еще не загружен, попробуем еще раз
        if (typeof initTelegramWebApp.attempts === 'undefined') {
            initTelegramWebApp.attempts = 0;
        }
        if (initTelegramWebApp.attempts < 5) {
            initTelegramWebApp.attempts++;
            setTimeout(initTelegramWebApp, 300);
        } else {
            // Если не удалось загрузить, продолжаем без Telegram API
            console.warn('Telegram WebApp API not available, continuing without it');
        }
    }
}

// Ожидание загрузки Telegram скрипта
function waitForTelegramScript(callback, maxAttempts = 10) {
    let attempts = 0;
    
    function check() {
        attempts++;
        
        // Проверяем, загружен ли скрипт Telegram
        if (window.Telegram && window.Telegram.WebApp) {
            callback();
            return;
        }
        
        // Или проверяем флаг onload
        if (window.telegramScriptLoaded) {
            // Даем немного времени на инициализацию объекта
            if (window.Telegram && window.Telegram.WebApp) {
                callback();
                return;
            }
        }
        
        // Если еще не загружен, проверяем снова
        if (attempts < maxAttempts) {
            setTimeout(check, 200);
        } else {
            // Если не загрузился, продолжаем без него
            console.warn('Telegram script not loaded, continuing without it');
            callback();
        }
    }
    
    check();
}

// Аватар в «Профиль» — 1 раз за сессию, чтобы меню не моргало при переключении страниц
function injectNavAvatar() {
    if (injectNavAvatar._done) return;
    var btn = document.querySelector('.nav-item[data-page="profile"]');
    if (!btn) return;
    var icon = btn.querySelector('.nav-icon');
    if (!icon) return;
    var tg = getTelegramWebApp();
    var photoUrl = (tg && tg.initDataUnsafe && tg.initDataUnsafe.user) ? tg.initDataUnsafe.user.photo_url : null;
    if (photoUrl) {
        var img = document.createElement('img');
        img.className = 'nav-avatar-img';
        img.alt = '';
        img.src = photoUrl;
        img.onerror = function () {
            icon.innerHTML = '<svg viewBox="0 0 24 24"><use href="#icon-user"/></svg>';
        };
        icon.innerHTML = '';
        icon.appendChild(img);
    } else {
        icon.innerHTML = '<svg viewBox="0 0 24 24"><use href="#icon-user"/></svg>';
    }
    injectNavAvatar._done = true;
}

// Синхронизация нижней навбара (persistent): active, видимость, padding у .page
function syncBottomNav(pageName) {
    var nav = document.getElementById('app-bottom-nav');
    if (!nav) return;
    if (pageName === 'agreement') {
        nav.classList.add('hidden');
        var page = document.querySelector('#app-container .page');
        if (page) page.classList.remove('has-bottom-nav');
        return;
    }
    nav.classList.remove('hidden');
    var page = document.querySelector('#app-container .page');
    if (page) page.classList.add('has-bottom-nav');
    var navActive = (pageName === 'tournament-detail' || pageName === 'tournaments') ? 'tournaments' : pageName;
    nav.querySelectorAll('.nav-item').forEach(function (btn) {
        btn.classList.toggle('active', btn.getAttribute('data-page') === navActive);
    });
}

// Индикатор: только transform + width. На «не-главных» страницах (about, qa, rating и т.п.) — скрывать.
function updateNavIndicator() {
    var nav = document.getElementById('app-bottom-nav');
    if (!nav || nav.classList.contains('hidden')) return;
    var active = nav.querySelector('.nav-item.active');
    var ind = nav.querySelector('.nav-indicator');
    if (!active) {
        if (ind) ind.style.display = 'none';
        return;
    }
    if (ind) ind.style.display = '';
    void nav.offsetHeight;
    var toLeft = active.offsetLeft;
    var toWidth = active.offsetWidth;
    var isNew = !ind;
    if (!ind) {
        ind = document.createElement('span');
        ind.className = 'nav-indicator';
        ind.style.webkitTransition = 'none';
        ind.style.transition = 'none';
        nav.insertBefore(ind, nav.firstChild);
    }
    ind.style.webkitTransform = 'translate3d(' + toLeft + 'px, 0, 0)';
    ind.style.transform = 'translate3d(' + toLeft + 'px, 0, 0)';
    ind.style.width = toWidth + 'px';
    if (isNew) {
        requestAnimationFrame(function () {
            ind.style.webkitTransition = '';
            ind.style.transition = '';
        });
    }
}

// Инициализация при загрузке DOM
function startApp() {
    console.log('Starting app...');
    
    // Ссылка сброса подписания: ?reset_agreement=SECRET — очищает agreement в localStorage и перезагружает
    const params = new URLSearchParams(location.search);
    const resetToken = params.get('reset_agreement');
    if (resetToken && resetToken === RESET_AGREEMENT_SECRET) {
        localStorage.removeItem('agreement_accepted');
        localStorage.removeItem('agreement_date');
        params.delete('reset_agreement');
        const newSearch = params.toString();
        const newUrl = location.pathname + (newSearch ? '?' + newSearch : '') + location.hash;
        history.replaceState({}, '', newUrl);
        location.reload();
        return;
    }
    
    // Проверка наличия контейнера
    const appContainer = document.getElementById('app-container');
    if (!appContainer) {
        console.error('app-container not found, retrying...');
        setTimeout(startApp, 100);
        return;
    }
    
    // Ждем загрузки Telegram скрипта перед инициализацией WebApp
    waitForTelegramScript(() => {
        initTelegramWebApp();
        const tg = getTelegramWebApp();
        if (tg && tg.initDataUnsafe && tg.initDataUnsafe.user) {
            fetch(API_URL + '/user/status', {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify({ user_id: tg.initDataUnsafe.user.id })
            })
                .then(r => r.json())
                .then(d => {
                    if (d && d.banned) {
                        hideLoadingIndicator();
                        showBannedPage();
                        return;
                    }
                    runAfterBanCheck();
                })
                .catch(() => runAfterBanCheck());
        } else {
            runAfterBanCheck();
        }
    });

    function runAfterBanCheck() {
        const forceHideLoader = setTimeout(() => {
            console.warn('Force hiding loading indicator after 3 seconds');
            hideLoadingIndicator();
        }, 3000);
        const loadTimeout = setTimeout(() => {
            console.warn('App load timeout, forcing basic page');
            clearTimeout(forceHideLoader);
            hideLoadingIndicator();
            showBasicPage();
        }, 15000);
        try {
            const agreementChecked = checkAgreement();
            if (agreementChecked) {
                Promise.race([
                    loadPage(getPageFromPath(), 'replace'),
                    new Promise((_, reject) => setTimeout(() => reject(new Error('Load timeout')), 10000))
                ])
                    .then(() => {
                        clearTimeout(loadTimeout);
                        clearTimeout(forceHideLoader);
                        hideLoadingIndicator();
                    })
                    .catch(err => {
                        console.error('Error loading home page:', err);
                        clearTimeout(loadTimeout);
                        clearTimeout(forceHideLoader);
                        hideLoadingIndicator();
                        showBasicPage();
                    });
            } else {
                const agreementTimeout = setTimeout(() => {
                    console.warn('Agreement load timeout, showing home page');
                    clearTimeout(loadTimeout);
                    clearTimeout(forceHideLoader);
                    hideLoadingIndicator();
                    showBasicPage();
                }, 10000);
                if (typeof window !== 'undefined') {
                    window._agreementTimeout = agreementTimeout;
                }
            }
        } catch (error) {
            console.error('Error starting app:', error);
            clearTimeout(loadTimeout);
            clearTimeout(forceHideLoader);
            hideLoadingIndicator();
            showBasicPage();
        }
    }
}

// Страница «Вы забанены» — при ban блокируется доступ
function showBannedPage() {
    const appContainer = document.getElementById('app-container');
    if (!appContainer) return;
    hideLoadingIndicator();
    appContainer.innerHTML = `
        <div class="page">
            <div class="content" style="text-align: center; padding: 40px 20px; color: #fff;">
                <h2 style="color: #fff; margin-bottom: 20px;">Вы забанены</h2>
                <p style="color: #ccc; margin-bottom: 20px;">Доступ к приложению для вас ограничен. По вопросам обращайтесь в поддержку.</p>
                <a href="https://t.me/pokerkursk_admin" style="color: #dc3545;">Написать в поддержку</a>
            </div>
        </div>
    `;
}

// Показать страницу ошибки
function showErrorPage() {
    const appContainer = document.getElementById('app-container');
    if (!appContainer) return;
    
    appContainer.innerHTML = `
        <div class="page">
            <div class="content" style="text-align: center; padding: 40px 20px; color: #fff;">
                <h2 style="color: #fff; margin-bottom: 20px;">Ошибка загрузки</h2>
                <p style="color: #ccc; margin-bottom: 20px;">Пожалуйста, проверьте подключение к интернету и попробуйте снова</p>
                <button onclick="window.location.reload()" style="background: #d32f2f; color: #fff; border: none; padding: 12px 24px; border-radius: 8px; cursor: pointer;">
                    Обновить страницу
                </button>
            </div>
        </div>
    `;
}

// Показать базовую страницу (fallback для iOS/miniApp - полная версия home.html)
function showBasicPage() {
    console.log('Showing basic page (fallback)');
    const appContainer = document.getElementById('app-container');
    if (!appContainer) {
        console.error('app-container not found in showBasicPage');
        return;
    }
    loadPageCSS('home');
    // Загружаем полную структуру главной страницы напрямую (как в home.html)
    appContainer.innerHTML = `
        <div id="home-page" class="page page--no-header">
            <div class="content">
        <!-- Ближайший турнир -->
                <section class="tournament-section">
                    <div class="section-header">
                        <h2 class="section-title">Ближайший турнир</h2>
                        <button class="filter-btn" data-action="openCityFilter">
                            <svg class="icon" viewBox="0 0 24 24"><use href="#icon-pin"/></svg>
                            <span>Курск</span>
                            <span class="chevron">▼</span>
                        </button>
                    </div>
                    <div class="tournaments-list">
                    <div class="tournament-card" style="cursor: pointer;">
                        <div class="tournament-info">
                            <h3 class="tournament-title">Загрузка...</h3>
                            <div class="tournament-badges">
                                <span class="badge">
                                    <svg class="icon" viewBox="0 0 24 24"><use href="#icon-people"/></svg>
                                    <span>…/…</span>
                                </span>
                                <span class="badge date">
                                    <svg class="icon" viewBox="0 0 24 24"><use href="#icon-clock"/></svg>
                                    <span>…</span>
                                </span>
                            </div>
                        </div>
                        <div class="tournament-image">
                            <svg class="chip-svg" viewBox="0 0 80 80"><use href="#icon-diamond-circle"/></svg>
                        </div>
                    </div>
                    </div>
                </section>

                <!-- Рейтинг PockerKursk -->
                <section class="rating-section">
                    <div class="rating-card">
                        <div class="rating-card__deco rating-card__deco--chips" aria-hidden="true">
                            <svg viewBox="0 0 100 50"><use href="#icon-chips-deco"/></svg>
                        </div>
                        <h2 class="rating-title">РЕЙТИНГ</h2>
                        <h3 class="rating-subtitle">POCKERKURSK</h3>
                        <button class="rating-btn" data-load-page="rating">
                            <svg class="icon" viewBox="0 0 24 24"><use href="#icon-star"/></svg>
                            <span>Рейтинг игроков</span>
                        </button>
                        <div class="trophy-wrap">
                            <svg viewBox="0 0 64 80"><use href="#icon-trophy"/></svg>
                        </div>
                    </div>
                </section>

                <section class="info-section">
                    <div class="info-card" data-load-page="qa">
                        <h2>Q&A</h2>
                    </div>
                    <div class="info-card" data-action="openSupport">
                        <h2>SUPPORT</h2>
                    </div>
                </section>

                <section class="about-section">
                    <div class="about-card" data-load-page="about">
                        <h2 class="about-title">О КЛУБЕ</h2>
                        <div class="chip-wrap">
                            <svg viewBox="0 0 80 80"><use href="#icon-chip"/></svg>
                        </div>
                    </div>
                </section>
            </div>
        </div>
    `;

    syncBottomNav('home');
    injectNavAvatar();
    updateNavIndicator();
    hideLoadingIndicator();
    var _tg = getTelegramWebApp();
    if (_tg && _tg.BackButton) { try { _tg.BackButton.hide(); } catch (_) {} }
    
    // Инициализируем страницу после загрузки HTML
    setTimeout(() => {
        try {
            if (typeof updateTime === 'function') {
                updateTime();
            }
            // Инициализируем главную страницу асинхронно, чтобы не блокировать
            if (typeof initHomePage === 'function') {
                // Запускаем в следующем тике, чтобы не блокировать рендеринг
                setTimeout(() => {
                    try {
                        initHomePage();
                    } catch (err) {
                        console.error('Error in initHomePage:', err);
                    }
                }, 50);
            }
        } catch (err) {
            console.error('Error initializing basic page:', err);
        }
    }, 50);
}

// Гарантируем, что индикатор загрузки будет скрыт через максимум 5 секунд
// Это защита от бесконечной загрузки
setTimeout(() => {
    const appContainer = document.getElementById('app-container');
    if (appContainer && appContainer.innerHTML.trim() === '') {
        console.warn('Emergency: app container is empty after 5 seconds, showing basic page');
        hideLoadingIndicator();
        showBasicPage();
    }
}, 5000);

if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', startApp);
} else {
    // DOM уже загружен
    startApp();
}

// Дополнительная защита: если через 3 секунды ничего не произошло, показываем базовую страницу
setTimeout(() => {
    const appContainer = document.getElementById('app-container');
    if (appContainer && appContainer.innerHTML.trim() === '') {
        console.warn('Emergency: app container is empty after 3 seconds, showing basic page');
        hideLoadingIndicator();
        showBasicPage();
    }
}, 3000);

// Проверка принятия соглашения (не блокирующая)
function checkAgreement() {
    try {
        // ВАЖНО: Сначала проверяем localStorage синхронно
        // Это предотвращает мигание соглашения, если оно уже было принято
        const agreementAccepted = localStorage.getItem('agreement_accepted');
        
        // Если соглашение уже принято, сразу возвращаем true
        if (agreementAccepted === 'true') {
            return true;
        }
        
        // Если соглашение не принято, проверяем, является ли пользователь из Telegram
        const tg = getTelegramWebApp();
        let isTelegram = false;
        if (tg && tg.initDataUnsafe) {
            try {
                isTelegram = tg.initDataUnsafe.user !== undefined;
            } catch (e) {
                console.warn('Error checking Telegram user:', e);
            }
        }
        
        // Показываем соглашение только если пользователь из Telegram и еще не принял
        if (isTelegram && !agreementAccepted) {
            // Загружаем соглашение асинхронно с таймаутом
            Promise.race([
                loadPage('agreement'),
                new Promise((_, reject) => 
                    setTimeout(() => reject(new Error('Agreement load timeout')), 2000)
                )
            ])
                .then(() => {
                    hideLoadingIndicator();
                })
                .catch(err => {
                    console.error('Error loading agreement:', err);
                    hideLoadingIndicator();
                    // Если не удалось загрузить соглашение, показываем главную страницу
                    showBasicPage();
                });
            return false;
        }
        return true;
    } catch (error) {
        console.error('Error checking agreement:', error);
        return true; // В случае ошибки продолжаем загрузку
    }
}

// Получение заголовка страницы
function getPageTitle(pageName) {
    const titles = {
        'home': 'PockerKursk - Главная',
        'rating': 'PockerKursk - Рейтинг',
        'tournaments': 'PockerKursk - Турниры',
        'about': 'PockerKursk - О клубе',
        'qa': 'PockerKursk - Q&A',
        'profile': 'PockerKursk - Профиль',
        'agreement': 'PockerKursk - Соглашение',
        'tournament-detail': 'PockerKursk - Турнир'
    };
    return titles[pageName] || 'PockerKursk';
}

// Загрузка CSS файла для страницы
function loadPageCSS(pageName) {
    const cssMap = {
        'home': 'styles/home.css',
        'rating': 'styles/rating.css',
        'tournaments': 'styles/home.css',
        'about': 'styles/about.css',
        'qa': 'styles/qa.css',
        'profile': 'styles/profile.css',
        'agreement': 'styles/agreement.css',
        'tournament-detail': 'styles/tournament-detail.css'
    };
    
    const cssFile = cssMap[pageName];
    if (!cssFile) return;
    
    // Проверяем, не загружен ли уже этот CSS
    const existingLink = document.querySelector(`link[data-page="${pageName}"]`);
    if (existingLink) return;
    
    // Удаляем старые CSS файлы страниц
    document.querySelectorAll('link[data-page]').forEach(link => link.remove());
    
    // Загружаем новый CSS
    const link = document.createElement('link');
    link.rel = 'stylesheet';
    link.href = cssFile + '?v=' + Date.now();
    link.setAttribute('data-page', pageName);
    document.head.appendChild(link);
}

// Всё на одном URL /. Страница — в history.state.page. Fallback для старых закладок по pathname
const routeMap = {
    '/': 'home', '/home': 'home', '/rating': 'rating', '/tournaments': 'tournaments', '/about': 'about',
    '/qa': 'qa', '/profile': 'profile', '/agreement': 'agreement', '/tournament-detail': 'tournament-detail'
};

function getPageFromPath() {
    if (window.history.state && window.history.state.page) return window.history.state.page;
    var p = (window.location.pathname || '').replace(/\/$/, '') || '/';
    return routeMap[p] || 'home';
}

function handleRouting(e) {
    var page = (e && e.state && e.state.page) || (window.history.state && window.history.state.page) || 'home';
    loadPage(page, false);
}

window.addEventListener('popstate', handleRouting);

function loadHomePage() { loadPage('home', true); }
function loadTournamentsPage() { loadPage('tournaments', true); }
function loadProfilePage() { loadPage('profile', true); }

// Кеш HTML страниц — повторные переходы без сетевого запроса
var pageCache = Object.create(null);

// Безопасная загрузка страницы с улучшенной обработкой ошибок для iOS
async function loadPage(pageName, updateUrl = true) {
    // Валидация имени страницы для защиты от path traversal
    const allowedPages = ['agreement', 'home', 'rating', 'tournaments', 'about', 'qa', 'profile', 'tournament-detail'];
    if (!allowedPages.includes(pageName)) {
        console.error('Invalid page name:', pageName);
        return;
    }
    
    // Всегда один URL /. Состояние — в history.state
    if (updateUrl === 'replace') {
        window.history.replaceState({ page: pageName }, '', '/');
    } else if (updateUrl === true) {
        window.history.pushState({ page: pageName }, '', '/');
    }
    
    // Обновляем заголовок страницы
    document.title = getPageTitle(pageName);
    
    const appContainer = document.getElementById('app-container');
    if (!appContainer) {
        console.error('app-container not found');
        return;
    }
    
    // Загружаем CSS для страницы (параллельно с возможным fetch)
    loadPageCSS(pageName);
    
    try {
        var pageUrl = new URL('pages/' + pageName + '.html', window.location.href).href;
        var html = pageCache[pageName];
        
        if (!html) {
            var fetchController, timeoutId;
            if (typeof AbortController !== 'undefined') {
                fetchController = new AbortController();
                timeoutId = setTimeout(function () { if (fetchController) fetchController.abort(); }, 8000);
            }
            var opts = { cache: 'default' };
            if (fetchController) opts.signal = fetchController.signal;
            var response = await fetch(pageUrl, opts);
            if (timeoutId) clearTimeout(timeoutId);
            if (!response.ok) throw new Error('Page not found: ' + response.status);
            html = await response.text();
            pageCache[pageName] = html;
        }
        
        var wrap = document.createElement('div');
        wrap.innerHTML = html;
        var bn = wrap.querySelector('.bottom-nav');
        if (bn) bn.remove();
        appContainer.innerHTML = wrap.innerHTML;

        syncBottomNav(pageName);
        updateNavIndicator();
        
        // Инициализация страницы
        if (pageName === 'agreement') {
            initAgreementPage();
        } else if (pageName === 'home') {
            initHomePage();
        } else if (pageName === 'rating') {
            initRatingPage();
        } else if (pageName === 'tournaments') {
            initTournamentsPage();
        } else if (pageName === 'tournament') {
            initTournamentPage();
        } else if (pageName === 'tournament-detail') {
            initTournamentDetailPage();
        } else if (pageName === 'profile') {
            initProfilePage();
        }
        
        var tg = getTelegramWebApp();
        if (tg && tg.BackButton) {
            try {
                if (pageName === 'home' || pageName === 'agreement') {
                    tg.BackButton.hide();
                } else {
                    tg.BackButton.offClick(telegramBackHandler);
                    tg.BackButton.onClick(telegramBackHandler);
                    tg.BackButton.show();
                }
            } catch (err) { console.warn('BackButton error', err); }
        }
        injectNavAvatar();
        if (pageName !== 'agreement') { setTimeout(updateNavIndicator, 300); }
        console.log('Page loaded successfully:', pageName);
    } catch (error) {
        console.error('Error loading page:', error);
        
        // Специальная обработка для AbortError (таймаут)
        if (error.name === 'AbortError') {
            console.error('Page load timeout for:', pageName);
        }
        
        // Для главной страницы показываем базовую версию вместо ошибки
        if (pageName === 'home') {
            showBasicPage();
        } else {
            appContainer.innerHTML = `
                <div class="page">
                    <div class="content" style="text-align: center; padding: 40px 20px;">
                        <h2 style="color: var(--text-primary); margin-bottom: 20px;">Ошибка загрузки</h2>
                        <p style="color: var(--text-secondary); margin-bottom: 20px;">Не удалось загрузить страницу: ${pageName}</p>
                        <button data-action="reload" style="background: var(--accent-red); color: var(--text-primary); border: none; padding: 12px 24px; border-radius: 8px; cursor: pointer; margin: 5px;">Обновить</button>
                        <button data-load-page="home" style="background: var(--accent-red); color: var(--text-primary); border: none; padding: 12px 24px; border-radius: 8px; cursor: pointer; margin: 5px;">На главную</button>
                    </div>
                </div>
            `;
            syncBottomNav('home');
            updateNavIndicator();
        }
        throw error;
    }
}

// Инициализация страницы соглашения
function initAgreementPage() {
    updateTime();
    
    const agreementContent = document.getElementById('agreement-content');
    const acceptBtn = document.getElementById('accept-btn');
    const scrollIndicator = document.getElementById('scroll-indicator');
    
    if (!agreementContent || !acceptBtn) return;
    
    function checkScroll() {
        const content = agreementContent;
        const scrollTop = content.scrollTop;
        const scrollHeight = content.scrollHeight;
        const clientHeight = content.clientHeight;
        
        const isScrolledToBottom = scrollTop + clientHeight >= scrollHeight - 50;
        
        if (isScrolledToBottom) {
            acceptBtn.disabled = false;
            scrollIndicator.classList.add('hidden');
        } else {
            acceptBtn.disabled = true;
            scrollIndicator.classList.remove('hidden');
        }
    }
    
    agreementContent.addEventListener('scroll', checkScroll);
    setTimeout(checkScroll, 100);
}

// Принятие соглашения — создаём игрока (TG ID Ник) и сохраняем в БД
function acceptAgreement() {
    const tg = getTelegramWebApp();
    if (!tg || !tg.initDataUnsafe || !tg.initDataUnsafe.user) {
        localStorage.setItem('agreement_accepted', 'true');
        localStorage.setItem('agreement_date', new Date().toISOString());
        loadPage('home');
        return;
    }
    const u = tg.initDataUnsafe.user;
    const nickname = (u.username || u.first_name || 'User').trim() || ('User_' + u.id);
    fetch(API_URL + '/agreement/accept', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ user_id: u.id, nickname: nickname })
    })
        .then(r => {
            if (r.status === 403) {
                showBannedPage();
                return null;
            }
            return r.json().catch(() => ({}));
        })
        .then(data => {
            if (!data) return;
            if (data.banned || (data.detail === 'banned')) {
                showBannedPage();
                return;
            }
            if (data.success) {
                localStorage.setItem('agreement_accepted', 'true');
                localStorage.setItem('agreement_date', new Date().toISOString());
                loadPage('home');
                return;
            }
            alert(data.message || data.detail || 'Ошибка сохранения');
        })
        .catch(() => alert('Ошибка сети'));
}

// Инициализация главной страницы
async function initHomePage() {
    updateTime();
    setInterval(updateTime, 60000);
    
    // Загрузить ближайший турнир с таймаутом для iOS
    try {
        const url = `${API_URL}/tournaments/upcoming`;
        console.log('Fetching tournament from:', url);
        
        // Таймаут для запроса (5 секунд для iOS)
        const controller = new AbortController();
        const timeoutId = setTimeout(() => controller.abort(), 5000);
        
        const response = await fetch(url, {
            method: 'GET',
            headers: {
                'Accept': 'application/json',
                'Content-Type': 'application/json',
            },
            credentials: 'omit',
            mode: 'cors',
            signal: controller.signal
        });
        
        clearTimeout(timeoutId);
        
        console.log('Response status:', response.status, response.statusText);
        
        // Проверить статус ответа
        if (!response.ok) {
            // Если 404 - нет турниров, это нормально
            if (response.status === 404) {
                try {
                    const errorData = await response.json();
                    console.log('No upcoming tournaments:', errorData.detail);
                } catch (e) {
                    console.log('No upcoming tournaments (no JSON response)');
                }
                // Показать сообщение об отсутствии турниров
                showNoTournamentsMessage();
                return;
            }
            // Для других ошибок выбросить исключение
            const errorText = await response.text().catch(() => 'Unknown error');
            console.error('API Error:', response.status, errorText);
            throw new Error(`HTTP error! status: ${response.status}, body: ${errorText}`);
        }
        
        const tournament = await response.json();
        
        // Проверить, что это не объект ошибки
        if (tournament && !tournament.detail) {
            updateTournamentCard(tournament);
        } else {
            // Показать сообщение об отсутствии турниров
            showNoTournamentsMessage();
        }
    } catch (error) {
        console.error('Error loading tournament:', error);
        // Если это таймаут или сетевая ошибка, просто показываем сообщение
        if (error.name === 'AbortError') {
            console.warn('Tournament fetch timeout');
        }
        // Показать сообщение об ошибке
        showNoTournamentsMessage();
    }
}

// Показать сообщение об отсутствии турниров
function showNoTournamentsMessage() {
    const card = document.querySelector('.tournament-card');
    if (!card) return;
    
    const title = card.querySelector('.tournament-title');
    const badges = card.querySelector('.tournament-badges');
    const image = card.querySelector('.tournament-image');
    
    if (title) {
        title.textContent = 'Нет предстоящих турниров';
        title.style.color = 'var(--text-secondary)';
    }
    
    if (badges) {
        badges.innerHTML = '<span class="badge date"><svg class="icon" viewBox="0 0 24 24"><use href="#icon-clock"/></svg><span>Скоро будут новые турниры</span></span>';
    }
    
    if (image) image.style.display = 'none';
    
    card.onclick = null;
    card.style.cursor = 'default';
}

// Обновление карточки турнира
function updateTournamentCard(tournament) {
    const card = document.querySelector('.tournament-card');
    if (!card) return;
    
    card.style.cursor = 'pointer';
    
    const image = card.querySelector('.tournament-image');
    if (image) image.style.display = '';
    
    const title = card.querySelector('.tournament-title');
    const badges = card.querySelector('.tournament-badges');
    
    if (title) {
        var name = (tournament.name || '').trim();
        title.textContent = /^\d+$/.test(name) ? ('Турнир № ' + name) : (name || '').toUpperCase();
        title.style.color = '';
    }
    
    if (badges) {
        var statusCl = tournament.is_full ? 'sold-out' : '';
        var dateStr = formatDate(tournament.date);
        badges.innerHTML = '<span class="badge ' + statusCl + '"><svg class="icon" viewBox="0 0 24 24"><use href="#icon-people"/></svg><span>' + (tournament.is_full ? 'Sold-out' : (tournament.registered || 0) + '/' + (tournament.max_players || 0)) + '</span></span><span class="badge date"><svg class="icon" viewBox="0 0 24 24"><use href="#icon-clock"/></svg><span>' + escapeHtml(dateStr) + '</span></span>';
    }
    
    // Добавить обработчик клика
    card.onclick = () => {
        localStorage.setItem('selected_tournament_id', tournament.id);
        loadPage('tournament-detail');
    };
}

// Инициализация страницы «Активные турниры»
async function initTournamentsPage() {
    var list = document.getElementById('tournaments-list');
    var empty = document.getElementById('tournaments-empty');
    if (!list) return;
    try {
        var r = await fetch(API_URL + '/tournaments/active');
        if (!r.ok) throw new Error('HTTP ' + r.status);
        var arr = await r.json();
        list.innerHTML = '';
        if (!arr || !arr.length) {
            if (empty) empty.style.display = 'block';
            return;
        }
        if (empty) empty.style.display = 'none';
        arr.forEach(function (t) {
            var card = document.createElement('div');
            card.className = 'tournament-card';
            card.style.cursor = 'pointer';
            var name = (t.name || '').trim();
            var titleText = /^\d+$/.test(name) ? ('Турнир № ' + name) : (name || '').toUpperCase();
            var statusCl = t.is_full ? 'sold-out' : '';
            var dateStr = formatDate(t.date);
            card.innerHTML = '<div class="tournament-info"><h3 class="tournament-title">' + escapeHtml(titleText) + '</h3><div class="tournament-badges"><span class="badge ' + statusCl + '"><svg class="icon" viewBox="0 0 24 24"><use href="#icon-people"/></svg><span>' + (t.is_full ? 'Sold-out' : (t.registered || 0) + '/' + (t.max_players || 0)) + '</span></span><span class="badge date"><svg class="icon" viewBox="0 0 24 24"><use href="#icon-clock"/></svg><span>' + escapeHtml(dateStr) + '</span></span></div></div><div class="tournament-image"><svg class="chip-svg" viewBox="0 0 80 80"><use href="#icon-diamond-circle"/></svg></div>';
            card.onclick = function () { localStorage.setItem('selected_tournament_id', String(t.id)); loadPage('tournament-detail'); };
            list.appendChild(card);
        });
    } catch (e) {
        console.error('initTournamentsPage', e);
        list.innerHTML = '';
        if (empty) { empty.textContent = 'Ошибка загрузки'; empty.style.display = 'block'; }
    }
}

// Инициализация страницы профиля
async function initProfilePage() {
    var tg = getTelegramWebApp();
    var userId = (tg && tg.initDataUnsafe && tg.initDataUnsafe.user && tg.initDataUnsafe.user.id) ? tg.initDataUnsafe.user.id : null;
    var photoUrl = (tg && tg.initDataUnsafe && tg.initDataUnsafe.user) ? tg.initDataUnsafe.user.photo_url : null;

    var avatarImg = document.getElementById('profile-avatar-img');
    var avatarFallback = document.getElementById('profile-avatar-fallback');
    var nickView = document.getElementById('profile-nick-view');
    var nickEdit = document.getElementById('profile-nick-edit');
    var nickText = document.getElementById('profile-nick-text');
    var nickInput = document.getElementById('profile-nick-input');
    var modMsg = document.getElementById('profile-moderation-msg');
    var editBtn = document.getElementById('profile-nick-edit-btn');
    var cancelBtn = document.getElementById('profile-nick-cancel-btn');
    var saveBtn = document.getElementById('profile-nick-save-btn');
    var tabActive = document.getElementById('profile-tab-active');
    var tabPast = document.getElementById('profile-tab-past');
    var listEl = document.getElementById('profile-history-list');
    var emptyEl = document.getElementById('profile-history-empty');

    function setEditMode(on) {
        if (on) {
            nickView.style.display = 'none';
            nickEdit.style.display = 'flex';
            if (nickInput) { nickInput.value = nickText.textContent || ''; nickInput.focus(); }
        } else {
            nickView.style.display = 'flex';
            nickEdit.style.display = 'none';
        }
    }

    function renderProfile(profile) {
        var nick = (profile && profile.nickname) ? String(profile.nickname) : '';
        var pending = (profile && profile.pending_nickname) ? String(profile.pending_nickname) : null;
        if (nickText) nickText.textContent = nick || '—';
        if (modMsg) {
            if (pending) {
                modMsg.textContent = 'Ваш ник ' + pending + ' на модерации';
                modMsg.style.display = 'block';
            } else {
                modMsg.textContent = '';
                modMsg.style.display = 'none';
            }
        }
        var avUrl = (profile && profile.avatar_url) ? profile.avatar_url : (photoUrl || '');
        if (avatarImg) {
            if (avUrl) {
                avatarImg.src = avUrl;
                avatarImg.style.display = 'block';
                avatarImg.onerror = function () { avatarImg.style.display = 'none'; if (avatarFallback) { avatarFallback.style.display = 'flex'; avatarFallback.textContent = (nick[0] || '?').toUpperCase(); } };
                if (avatarFallback) avatarFallback.style.display = 'none';
            } else {
                avatarImg.removeAttribute('src');
                avatarImg.style.display = 'none';
                if (avatarFallback) { avatarFallback.style.display = 'flex'; avatarFallback.textContent = (nick[0] || '?').toUpperCase(); }
            }
        }
    }

    function loadHistory(tab) {
        if (!userId || !listEl) return;
        var url = API_URL + '/profile/my-tournaments?user_id=' + encodeURIComponent(userId) + '&tab=' + encodeURIComponent(tab);
        fetch(url).then(function(r) { return r.json(); }).then(function(arr) {
            listEl.innerHTML = '';
            if (arr && arr.length) {
                arr.forEach(function(t) {
                    var a = document.createElement('a');
                    a.className = 'profile-history-card';
                    a.href = '#';
                    a.dataset.tournamentId = String(t.id);
                    var dateStr = t.date ? formatDate(t.date) : '—';
                    a.innerHTML = '<div class="profile-history-card-title">' + escapeHtml(t.name || '') + '</div><div class="profile-history-card-meta">' + escapeHtml(dateStr) + (t.address ? ' · ' + escapeHtml(t.address) : '') + '</div>';
                    a.onclick = function(e) { e.preventDefault(); localStorage.setItem('selected_tournament_id', String(t.id)); loadPage('tournament-detail'); };
                    listEl.appendChild(a);
                });
            } else {
                var p = document.createElement('p');
                p.className = 'profile-history-empty';
                p.textContent = 'Нет данных';
                listEl.appendChild(p);
            }
        }).catch(function() {
            listEl.innerHTML = '';
            var p = document.createElement('p');
            p.className = 'profile-history-empty';
            p.textContent = 'Ошибка загрузки';
            listEl.appendChild(p);
        });
    }

    if (editBtn) editBtn.onclick = function() { setEditMode(true); };
    if (cancelBtn) cancelBtn.onclick = function() { setEditMode(false); };
    if (saveBtn) saveBtn.onclick = function() {
        var newNick = (nickInput && nickInput.value) ? nickInput.value.trim() : '';
        if (!newNick) return;
        if (!userId) { alert('Откройте приложение через Telegram.'); return; }
        saveBtn.disabled = true;
        fetch(API_URL + '/profile/nickname-request', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ user_id: userId, new_nickname: newNick })
        }).then(function(r) { return r.json(); }).then(function(d) {
            setEditMode(false);
            if (d && d.success) {
                var u = API_URL + '/profile?user_id=' + encodeURIComponent(userId);
                fetch(u).then(function(r) { return r.json(); }).then(function(p) { renderProfile(p); });
            } else {
                alert(d && d.message ? d.message : 'Ошибка');
            }
        }).catch(function() { alert('Ошибка сети'); }).finally(function() { saveBtn.disabled = false; });
    };

    if (tabActive) tabActive.onclick = function() { tabActive.classList.add('active'); if (tabPast) tabPast.classList.remove('active'); loadHistory('active'); };
    if (tabPast) tabPast.onclick = function() { tabPast.classList.add('active'); if (tabActive) tabActive.classList.remove('active'); loadHistory('past'); };

    if (!userId) {
        if (nickText) nickText.textContent = '—';
        if (modMsg) modMsg.style.display = 'none';
        if (avatarFallback) { avatarFallback.style.display = 'flex'; avatarFallback.textContent = '?'; }
        if (avatarImg) { avatarImg.style.display = 'none'; }
        return;
    }
    try {
        var profRes = await fetch(API_URL + '/profile?user_id=' + encodeURIComponent(userId));
        var profile = await profRes.json().catch(function() { return {}; });
        renderProfile(profile);
    } catch (e) {
        renderProfile({});
    }
    loadHistory('active');
}

// Инициализация страницы рейтинга (новый API: 6 мес., годовой, победители)
async function initRatingPage() {
    var period = 'month_1';
    var sel = document.getElementById('rating-period');
    if (sel) {
        period = sel.value || 'month_1';
        if (!sel._bound) {
            sel._bound = true;
            sel.addEventListener('change', function () { initRatingPage(); });
        }
    }
    var labelEl = document.getElementById('rating-period-label');
    try {
        var response = await fetch(API_URL + '/rating?period=' + encodeURIComponent(period));
        if (!response.ok) throw new Error('HTTP ' + response.status);
        var data = await response.json();
        if (data && data.period_label !== undefined) {
            if (labelEl) labelEl.textContent = data.period_label;
            loadRatingEntries(data.entries || []);
        } else {
            if (labelEl) labelEl.textContent = '';
            loadRatingEntries([]);
        }
    } catch (e) {
        console.error('Error loading rating:', e);
        if (labelEl) labelEl.textContent = '';
        loadRatingEntries([]);
    }
}

function loadRatingEntries(entries) {
    var list = document.getElementById('leaderboard-list');
    if (!list) return;
    list.innerHTML = '';
    entries.forEach(function (e) {
        var item = document.createElement('div');
        item.className = 'leaderboard-item';
        var place = document.createElement('div');
        place.className = 'place-col';
        place.textContent = '#' + (e.rank || 0);
        var info = document.createElement('div');
        info.className = 'player-info';
        var nick = document.createElement('div');
        nick.className = 'player-nickname';
        nick.textContent = escapeHtml(e.nickname || '');
        info.appendChild(nick);
        var pts = document.createElement('div');
        pts.className = 'points-col';
        pts.textContent = String(e.points != null ? e.points : 0);
        item.appendChild(place);
        item.appendChild(info);
        item.appendChild(pts);
        list.appendChild(item);
    });
}

// Экранирование HTML для защиты от XSS
function escapeHtml(text) {
    const div = document.createElement('div');
    div.textContent = text;
    return div.innerHTML;
}

// Безопасное создание элемента аватара
function createAvatarElement(player) {
    const avatarDiv = document.createElement('div');
    avatarDiv.className = 'player-avatar';
    
    if (player.avatar_url && player.avatar_url.startsWith('http')) {
        avatarDiv.style.backgroundImage = `url('${escapeHtml(player.avatar_url)}')`;
    } else {
        const color = player.color || '#4a9eff';
        avatarDiv.style.backgroundColor = color;
        avatarDiv.textContent = escapeHtml(player.nickname[0] || '?');
    }
    
    return avatarDiv;
}

// Загрузить рейтинг
function loadLeaderboard(players) {
    const leaderboardList = document.getElementById('leaderboard-list');
    if (!leaderboardList) return;
    
    leaderboardList.innerHTML = '';
    
    players.forEach((player, index) => {
        const item = document.createElement('div');
        item.className = 'leaderboard-item';
        
        const playerInfo = document.createElement('div');
        playerInfo.className = 'player-info';
        
        const rank = document.createElement('span');
        rank.className = 'rank';
        rank.textContent = '#' + (index + 1);
        playerInfo.appendChild(rank);
        
        const avatar = createAvatarElement(player);
        playerInfo.appendChild(avatar);
        
        const playerDetails = document.createElement('div');
        const nicknameDiv = document.createElement('div');
        nicknameDiv.className = 'player-nickname';
        nicknameDiv.textContent = escapeHtml(player.nickname || 'Unknown');
        if (player.is_admin) {
            nicknameDiv.textContent += ' 👑';
        }
        playerDetails.appendChild(nicknameDiv);
        playerInfo.appendChild(playerDetails);
        
        const knockoutsDiv = document.createElement('div');
        knockoutsDiv.className = 'player-stats';
        knockoutsDiv.textContent = player.knockouts || 0;
        
        const ratingDiv = document.createElement('div');
        ratingDiv.className = 'player-stats';
        ratingDiv.textContent = player.rating || 0;
        
        item.appendChild(playerInfo);
        item.appendChild(knockoutsDiv);
        item.appendChild(ratingDiv);
        
        leaderboardList.appendChild(item);
    });
}

// Инициализация страницы турнира
async function initTournamentDetailPage() {
    const tournamentId = localStorage.getItem('selected_tournament_id');
    if (!tournamentId) {
        loadPage('home');
        return;
    }
    var url = API_URL + '/tournaments/' + tournamentId;
    var tg = getTelegramWebApp();
    if (tg && tg.initDataUnsafe && tg.initDataUnsafe.user && tg.initDataUnsafe.user.id) {
        url += '?user_id=' + encodeURIComponent(tg.initDataUnsafe.user.id);
    }
    try {
        const response = await fetch(url);
        if (!response.ok) {
            if (response.status === 404) {
                console.log('Tournament not found');
                loadPage('home');
                return;
            }
            throw new Error('HTTP error! status: ' + response.status);
        }
        const tournament = await response.json();
        if (tournament && !tournament.detail) {
            displayTournamentDetail(tournament);
        } else {
            loadPage('home');
        }
    } catch (error) {
        console.error('Error loading tournament:', error);
        loadPage('home');
    }
}

// Отображение деталей турнира
function displayTournamentDetail(tournament) {
    const title = document.querySelector('.tournament-detail-title');
    if (title) title.textContent = escapeHtml(tournament.name || '').toUpperCase();
    
    const addressWrap = document.getElementById('tournament-address-wrap');
    const address = document.getElementById('tournament-address');
    if (address) {
        if (tournament.address) {
            address.textContent = escapeHtml(tournament.address);
            if (addressWrap) addressWrap.style.display = '';
        } else {
            if (addressWrap) addressWrap.style.display = 'none';
        }
    }
    
    const date = document.getElementById('tournament-date');
    if (date && tournament.date) date.textContent = formatDate(tournament.date);
    
    const rules = document.getElementById('tournament-rules');
    if (rules) rules.textContent = escapeHtml(tournament.rules || '') || '—';
    
    var statusLabel = document.getElementById('tournament-status-label');
    var participateBtn = document.getElementById('participate-btn');
    if (statusLabel) statusLabel.textContent = '';
    if (participateBtn) {
        participateBtn.disabled = false;
        participateBtn.classList.remove('tournament-btn-dark', 'tournament-btn-white');
        var isReg = !!tournament.is_registered;
        var qPos = tournament.queue_position != null ? parseInt(tournament.queue_position, 10) : null;
        if (isReg) {
            if (statusLabel) statusLabel.textContent = 'Вы зарегистрированы';
            participateBtn.textContent = 'Отказаться от места';
            participateBtn.classList.add('tournament-btn-dark');
            participateBtn.setAttribute('data-action', 'unregisterFromTournament');
        } else if (qPos != null && qPos >= 1) {
            if (statusLabel) statusLabel.textContent = 'Вы в очереди';
            participateBtn.textContent = 'Вы ' + qPos + ' в очереди';
            participateBtn.classList.add('tournament-btn-dark');
            participateBtn.setAttribute('data-action', 'leaveQueue');
        } else if (tournament.is_full) {
            if (statusLabel) statusLabel.textContent = '';
            participateBtn.textContent = 'Встать в очередь';
            participateBtn.classList.add('tournament-btn-white');
            participateBtn.setAttribute('data-action', 'joinQueue');
        } else {
            if (statusLabel) statusLabel.textContent = '';
            participateBtn.textContent = 'Участвовать';
            participateBtn.classList.add('tournament-btn-white');
            participateBtn.setAttribute('data-action', 'registerForTournament');
        }
    }
}

// Обновление времени
function updateTime() {
    const now = new Date();
    const hours = String(now.getHours()).padStart(2, '0');
    const minutes = String(now.getMinutes()).padStart(2, '0');
    const timeElements = document.querySelectorAll('.time, #current-time, #agreement-time');
    timeElements.forEach(el => {
        if (el) el.textContent = `${hours}:${minutes}`;
    });
}

// Форматирование даты
function formatDate(dateString) {
    const date = new Date(dateString);
    const day = String(date.getDate()).padStart(2, '0');
    const month = String(date.getMonth() + 1).padStart(2, '0');
    const hours = String(date.getHours()).padStart(2, '0');
    const minutes = String(date.getMinutes()).padStart(2, '0');
    return `${day}.${month} / ${hours}:${minutes}`;
}

// Закрыть приложение
function closeApp() {
    const tg = getTelegramWebApp();
    if (tg && tg.close) {
        try {
            tg.close();
        } catch (error) {
            console.warn('Error closing app:', error);
            // Если не в Telegram, просто ничего не делаем
        }
    }
}

// Открыть поддержку
function openSupport() {
    const tg = getTelegramWebApp();
    const supportUrl = 'https://t.me/pokerkursk_admin';
    
    if (tg && tg.openLink) {
        try {
            if (tg.initDataUnsafe?.user) {
                tg.openLink(supportUrl, { try_instant_view: true });
            } else {
                tg.openLink(supportUrl);
            }
        } catch (error) {
            console.warn('Error opening support:', error);
            // Fallback: открыть в новом окне
            window.open(supportUrl, '_blank');
        }
    } else {
        // Если не в Telegram, открыть в новом окне
        window.open(supportUrl, '_blank');
    }
}

// Регистрация на турнир
function registerForTournament() {
    const tournamentId = localStorage.getItem('selected_tournament_id');
    if (!tournamentId) {
        alert('Ошибка: турнир не выбран');
        return;
    }
    
    // Получить user_id из Telegram (защита от подделки)
    const tg = getTelegramWebApp();
    if (!tg || !tg.initDataUnsafe || !tg.initDataUnsafe.user) {
        alert('Ошибка: не удалось получить ID пользователя. Пожалуйста, откройте приложение через Telegram.');
        return;
    }
    
    const userId = tg.initDataUnsafe.user.id;
    if (!userId) {
        alert('Ошибка: не удалось получить ID пользователя');
        return;
    }
    
    // Отключить кнопку во время запроса
    const participateBtn = document.getElementById('participate-btn');
    if (participateBtn) {
        participateBtn.disabled = true;
        participateBtn.textContent = 'Регистрация...';
    }
    
    // Регистрация через API
    fetch(`${API_URL}/tournaments/${tournamentId}/register`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ user_id: userId })
    })
    .then(async function(response) {
        var text = await response.text();
        var data = {};
        try { data = text ? JSON.parse(text) : {}; } catch (e) { /* ответ не JSON */ }
        var msg = data.message || (typeof data.detail === 'string' ? data.detail : (Array.isArray(data.detail) && data.detail[0] && data.detail[0].msg ? data.detail[0].msg : null)) || (response.ok ? '' : 'Ошибка сервера (HTTP ' + response.status + ')') || 'Ошибка регистрации';
        if (data.success) {
            if (typeof initTournamentDetailPage === 'function') initTournamentDetailPage();
        } else {
            alert(msg);
            if (typeof initTournamentDetailPage === 'function') initTournamentDetailPage();
        }
    })
    .catch(function(error) {
        console.error('Register error:', error);
        alert('Ошибка регистрации. Проверьте интернет и откройте приложение через Telegram.');
        if (typeof initTournamentDetailPage === 'function') initTournamentDetailPage();
    });
}

function _tournamentApiBody() {
    var tg = getTelegramWebApp();
    if (!tg || !tg.initDataUnsafe || !tg.initDataUnsafe.user || !tg.initDataUnsafe.user.id) {
        alert('Откройте приложение через Telegram.');
        return null;
    }
    return { user_id: tg.initDataUnsafe.user.id };
}

function unregisterFromTournament() {
    if (!confirm('Отказаться от места в турнире?')) return;
    var tid = localStorage.getItem('selected_tournament_id');
    if (!tid) { alert('Турнир не выбран'); return; }
    var body = _tournamentApiBody();
    if (!body) return;
    var btn = document.getElementById('participate-btn');
    if (btn) { btn.disabled = true; btn.textContent = 'Отмена...'; }
    fetch(API_URL + '/tournaments/' + tid + '/unregister', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) })
        .then(function(r) { return r.json().catch(function() { return {}; }); })
        .then(function(data) {
            if (data && data.success) { if (typeof initTournamentDetailPage === 'function') initTournamentDetailPage(); }
            else { alert(data && data.message ? data.message : 'Ошибка'); if (typeof initTournamentDetailPage === 'function') initTournamentDetailPage(); }
        })
        .catch(function(e) { console.error(e); alert('Ошибка сети.'); if (typeof initTournamentDetailPage === 'function') initTournamentDetailPage(); });
}

function joinQueue() {
    var tid = localStorage.getItem('selected_tournament_id');
    if (!tid) { alert('Турнир не выбран'); return; }
    var body = _tournamentApiBody();
    if (!body) return;
    var btn = document.getElementById('participate-btn');
    if (btn) { btn.disabled = true; btn.textContent = 'Добавление в очередь...'; }
    fetch(API_URL + '/tournaments/' + tid + '/queue', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) })
        .then(function(r) { return r.json().catch(function() { return {}; }); })
        .then(function(data) {
            if (data && data.success) { if (typeof initTournamentDetailPage === 'function') initTournamentDetailPage(); }
            else { alert(data && data.message ? data.message : 'Ошибка'); if (typeof initTournamentDetailPage === 'function') initTournamentDetailPage(); }
        })
        .catch(function(e) { console.error(e); alert('Ошибка сети.'); if (typeof initTournamentDetailPage === 'function') initTournamentDetailPage(); });
}

function leaveQueue() {
    if (!confirm('Покинуть очередь?')) return;
    var tid = localStorage.getItem('selected_tournament_id');
    if (!tid) { alert('Турнир не выбран'); return; }
    var body = _tournamentApiBody();
    if (!body) return;
    var btn = document.getElementById('participate-btn');
    if (btn) { btn.disabled = true; btn.textContent = 'Выход из очереди...'; }
    fetch(API_URL + '/tournaments/' + tid + '/queue/leave', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) })
        .then(function(r) { return r.json().catch(function() { return {}; }); })
        .then(function(data) {
            if (data && data.success) { if (typeof initTournamentDetailPage === 'function') initTournamentDetailPage(); }
            else { alert(data && data.message ? data.message : 'Ошибка'); if (typeof initTournamentDetailPage === 'function') initTournamentDetailPage(); }
        })
        .catch(function(e) { console.error(e); alert('Ошибка сети.'); if (typeof initTournamentDetailPage === 'function') initTournamentDetailPage(); });
}

// --- Модальные окна и действия кнопок ---

function hideAppModal() {
    document.getElementById('app-modal-root')?.remove();
}

function showAppModal(opts) {
    hideAppModal();
    var root = document.createElement('div');
    root.id = 'app-modal-root';
    var html = '<div class="app-modal"><div class="app-modal__title">' + (opts.title || '') + '</div>';
    if (opts.list) {
        html += '<div class="app-modal__list">';
        opts.list.forEach(function (it) {
            html += '<div class="app-modal__list-item" data-value="' + (it.value || it.text) + '" data-text="' + (it.text || '').replace(/"/g, '&quot;') + '">' + (it.text || '') + '</div>';
        });
        html += '</div>';
    } else if (opts.message) {
        html += '<div class="app-modal__body">' + opts.message + '</div>';
    }
    if (opts.buttons && opts.buttons.length) {
        html += '<div class="app-modal__actions">';
        opts.buttons.forEach(function (b) {
            var c = b.primary ? ' app-modal__btn--primary' : ' app-modal__btn--default';
            html += '<button class="app-modal__btn' + c + '" type="button">' + (b.text || 'OK') + '</button>';
        });
        html += '</div>';
    }
    html += '</div>';
    root.innerHTML = html;
    root.onclick = function (e) {
        if (e.target === root) hideAppModal();
    };
    var modal = root.querySelector('.app-modal');
    if (modal) modal.onclick = function (e) { e.stopPropagation(); };

    if (opts.list && opts.onSelect) {
        root.querySelectorAll('.app-modal__list-item').forEach(function (el) {
            el.onclick = function () {
                opts.onSelect(el.getAttribute('data-value'), el.getAttribute('data-text'));
            };
        });
    }
    if (opts.buttons) {
        var btns = root.querySelectorAll('.app-modal__actions .app-modal__btn');
        opts.buttons.forEach(function (b, i) {
            if (btns[i] && b.onClick) {
                btns[i].onclick = function () { b.onClick(); };
            }
        });
    }
    document.body.appendChild(root);
}

function openCityFilter() {
    showAppModal({
        title: 'Город',
        message: 'В данный момент доступен только Курск.',
        buttons: [{ text: 'Понятно', onClick: hideAppModal }]
    });
}

function openMoreMenu() {
    showAppModal({
        title: 'Меню',
        message: '',
        buttons: [
            { text: 'О клубе', onClick: function () { hideAppModal(); loadPage('about'); } },
            { text: 'Закрыть приложение', primary: true, onClick: function () { hideAppModal(); closeApp(); } }
        ]
    });
}

function goBack() {
    if (window.history.length > 1) {
        window.history.back();
    } else {
        loadPage('home');
    }
}

function headerBack() {
    goBack();
}

var telegramBackHandler = function () { goBack(); };

var SEASON_OPTIONS = ['Январская', 'Февральская', 'Мартовская', 'Апрельская', 'Майская', 'Июньская', 'Июльская', 'Августовская', 'Сентябрьская', 'Октябрьская', 'Ноябрьская', 'Декабрьская'];
var CITY_OPTIONS = ['Курск'];

function openFilterDropdown(btn, type) {
    var items = (type === 'season') ? SEASON_OPTIONS : CITY_OPTIONS;
    var list = items.map(function (t) { return { text: t, value: t }; });
    showAppModal({
        title: type === 'season' ? 'Сезон' : 'Город',
        list: list,
        onSelect: function (val, text) {
            var el = btn && btn.querySelector && btn.querySelector('.filter-dropdown-value');
            if (el) el.textContent = text;
            hideAppModal();
        }
    });
}

function toggleRatingType(btn) {
    var c = btn && btn.closest && btn.closest('.rating-filters');
    if (!c) return;
    c.querySelectorAll('.filter-tab').forEach(function (t) { t.classList.remove('active'); });
    btn.classList.add('active');
    initRatingPage();
}

// Экспорт функций в window (для onclick и внешнего доступа)
window.loadPage = loadPage;
window.loadHomePage = loadHomePage;
window.loadTournamentsPage = loadTournamentsPage;
window.loadProfilePage = loadProfilePage;
window.closeApp = closeApp;
window.openSupport = openSupport;
window.acceptAgreement = acceptAgreement;
window.registerForTournament = registerForTournament;
window.unregisterFromTournament = unregisterFromTournament;
window.joinQueue = joinQueue;
window.leaveQueue = leaveQueue;
window.openCityFilter = openCityFilter;
window.openMoreMenu = openMoreMenu;
window.goBack = goBack;
window.headerBack = headerBack;
window.openFilterDropdown = openFilterDropdown;
window.toggleRatingType = toggleRatingType;
window.hideAppModal = hideAppModal;

// Делегирование кликов: кнопки работают даже при загрузке HTML через fetch
document.addEventListener('click', function (e) {
    var el = e.target.closest('[data-load-page]');
    if (el) {
        e.preventDefault();
        var p = el.getAttribute('data-load-page');
        if (!p) return;
        if (p === 'home') loadHomePage();
        else if (p === 'rating') loadPage('rating', true);
        else if (p === 'profile') loadProfilePage();
        else if (typeof loadPage === 'function') loadPage(p, true);
        return;
    }
    el = e.target.closest('[data-action]');
    if (el) {
        e.preventDefault();
        var a = el.getAttribute('data-action');
        if (a === 'openCityFilter') openCityFilter();
        else if (a === 'openMoreMenu') openMoreMenu();
        else if (a === 'headerBack') headerBack();
        else if (a === 'goBack') goBack();
        else if (a === 'openFilterDropdown') openFilterDropdown(el, el.getAttribute('data-filter-type') || 'season');
        else if (a === 'toggleRatingType') toggleRatingType(el);
        else if (a === 'openSupport') openSupport();
        else if (a === 'acceptAgreement' && !el.disabled) acceptAgreement();
        else if (a === 'closeApp') closeApp();
        else if (a === 'registerForTournament') registerForTournament();
        else if (a === 'unregisterFromTournament') unregisterFromTournament();
        else if (a === 'joinQueue') joinQueue();
        else if (a === 'leaveQueue') leaveQueue();
        else if (a === 'reload') window.location.reload();
    }
});

// Префетч оставшихся страниц в фоне (about, qa, profile)
(function () {
    function prefetch() {
        ['about', 'qa', 'profile'].forEach(function (p) {
            fetch(new URL('pages/' + p + '.html', window.location.href).href, { cache: 'default' });
        });
    }
    if (typeof requestIdleCallback !== 'undefined') {
        requestIdleCallback(prefetch, { timeout: 4000 });
    } else {
        setTimeout(prefetch, 2500);
    }
})();
