# STATE

Updated: 2026-12-04 (FAQ, атрибуция и защита админки задеплоены и проверены; очередь = PSI/CSP/og-image)

## Goal
Live multilingual Django site for Gold Clean (Warsaw cleaning service); security, SEO and performance hardening + opt-in Telegram lead bot on main, deployed by the owner (push → server pull → compose).

## Done (latest first, at most 8)
- **Аккаунт Анны `bbedd56` (НЕ задеплоено):** `create_staff_user` — интерактивный пароль (без истории шелла), staff без суперпользователя, ровно 12 прав (лиды просмотр/статусы, заказы просмотр/статусы, BotFaq полностью, тексты сайта, услуги/профили просмотр); идемпотентен — перезапуск обновляет права, пароль не трогает. 113 тестов зелёные.
- **Видимость писем + чистка телефонов `402dd4a` + `4db6e77`:** не ушедшее письмо подтверждения теперь пишется в лог (fail_silently больше не прячет SMTP); синк срезает экранирующую точку интеграции (`.+48…`), 78 исторических строк почищены. **Диагноз IG-email закрыт 2026-12-05:** письмо не уходило потому, что после 23.09.2026 форма лида потеряла вопрос Email (в БД 241/472 с почтой, последняя — 23.09; хвост листа пустой, синк читает верно, SMTP жив) — Анна чинит вопрос Email в текущей форме Meta; после этого письма потекут автоматически. 231 лид без адреса доступны по телефону и кнопке копирования ссылки.
- **Open-door бот + кнопка ссылки лида `e9d02b5` (НЕ задеплоено):** /start без заявки заводит карточку `source='bot'` (имя и язык из Telegram-профиля; повторный start не дублирует карточки); клиент без номера при «перезвонить» получает запрос телефона в чате, номер сохраняется и завершает воронку; на карточке лида кнопка «Скопировать Telegram-ссылку» — Анна вставляет личную ссылку в любые DM (Instagram/WhatsApp/FB). Миграция `0021` (choices). 111 тестов зелёные.
- **Зеркало диалога + gemini-3.5-flash-lite `c4a83f8` (НЕ задеплоено):** рабочий чат читает переписку сверху вниз (вопрос лида → ответ бота, оба с CRM-ссылкой); дефолт модели сменён после закрытия gemini-2.5-flash (404 от Google, владелец добавил TG_AI_MODEL=gemini-3.5-flash-lite в .env).
- **Навигация воронки `4bcebff` DEPLOYED 2026-12-05:** `[◀ Назад][🏠 Меню]` на шагах частоты/контакта и `[🏠 Меню]` на финале; владельцем подтверждено вживую.
- **ИИ-автоответ `c8b8c33` DEPLOYED 2026-12-05:** длинный хвост — Gemini Flash по фактическому тарифу AI Studio (REST, ноль пакетов), отвечает только по фактам из БД; сбой/квота → умный дефолт с кнопками; суточный лимит 100; kill-switch `TG_AI_REPLY_ENABLED`. Владелец добавил ключ и задеплоил; живой тест ответа за владельцем.
- **Защита админки `74c6c73` DEPLOYED 2026-12-04:** путь панели из env `ADMIN_URL_PATH` (проверено снаружи: старый `/admin/` → 404, сайт 200, кнопка TG на месте), все ссылки через `core.utils.admin_path`, `AdminLoginThrottleMiddleware` — 10 POST логина / 5 мин на IP (429 сверх). 92 теста зелёные.
- **FAQ-автоответы `799428f` DEPLOYED 2026-12-04:** `BotFaq` (триггеры + ответы pl/en/ru/uk, правятся Анной в админке; её ответы главнее встроенных) + посев из фактов сайта (отмена 50 zł, скидки 20/15/10 + нов. клиенты, оплата наличными/картой, окна отдельной услугой, выезд по городу). Цена знает названную услугу, приветствие возвращает в воронку.
- **Атрибуция заказов `049f051` DEPLOYED 2026-12-04:** `?lead=<токен>` в ссылке калькулятора → сессия → заказ отмечает карточку лида (`order_status`, `order_amount`) + заметка «Лид стал заказом на N zł» в рабочий чат.
- **Lead bot DEPLOYED and verified `542d938..31eee8f` (2026-12-03):** сервер fast-forward `16ec955..31eee8f`, миграции `0016–0018` OK — 486 существующих лидов получили токены (0 без токена); `setup_telegram_webhook` → pending 0; живые ворота владельца пройдены на всех языках: hero-кнопка → лид-попап → кнопка Telegram → Start → воронка → один итог в рабочем чате; автоответы и пересылка работают. Полировочные коммиты в том же деплое: `bd30982` (answerCallbackQuery до обработки), `31eee8f` (эмодзи-иконки шагов).
- **Бонус-фикс при деплое:** серверный `.env` держал обрезанный `TELEGRAM_BOT_TOKEN` (35-символьный хвост без префикса `id:` — getMe отвечал 404, уведомления сайта молча падали) — полный токен восстановлен из BotFather, уведомления в рабочий чат возобновились. Проверка токена теперь: `len=46` + `getMe` → 200.
- `16ec955` a11y: aria-label, тёмный текст на золотых CTA, зоны нажатия карусели. В проде с 2026-12-02.
- `9a2f789` robots без Llms-Txt, llms.txt как Markdown, CSP для шрифтов Google.
- `b9a916d` + `5ac6d37` один `<link>` Google Fonts; page-scoped flatpickr/glightbox/swiper/tsparticles.
- `99cb8b5` + `6088dfa` WebP для иконок и загрузок, preload hero (media 3 466 KB → ~1 MB).
- Audit step 2 (`674325f..f77b76c`): rate limits, env-секреты, validation/escaping, webhook dedupe, SRI, JSON-LD, sitemap на реальном домене.

## Metrics
- PageSpeed mobile: Performance **72**, LCP **7.9 s** (элемент LCP не идентифицирован), FCP ~2.2 s, CLS 0; desktop 80.
- Homepage media ~1 MB; SSL Labs **A+**; SecurityHeaders **B** (до включения CSP_ENFORCE).

## Next
0. **OWNER: задеплоить зеркальный раунд + open door (`c4a83f8` + `e9d02b5`):** миграция `0021` применится в entrypoint → `git pull` → `docker compose restart web`. Ворота: сообщение в боте → в рабочем чате пара «пишет» → «Бот ответил»; /start из поиска (без ссылки) → карточка «bot» + приветствие; «Просим перезвонить» без номера → бот просит телефон в чате, ввод номера → карточка менеджерам; на карточке лида в админке — кнопка «Скопировать Telegram-ссылку».
1. PSI mobile `?v=8` на `https://goldclean2026.pl/pl/?v=8` → ожидания: Accessibility > 84, Agentic 3/3, Best Practices 100; снять **LCP breakdown** (элемент + фазы) — вход для последнего рывка LCP.
2. CSP: `docker compose logs web 2>&1 | grep 'CSP violation'` → при чистом логе `CSP_ENFORCE=True` в серверном `.env` + `docker compose up -d web` → SecurityHeaders A.
3. DNS: `CAA 0 issue "letsencrypt.org"`; решение по HSTS preload (выключено осознанно).
4. OWNER: `static/images/og-image.jpg` (1200×630, промпт в AUDIT_STEP2 WP9.5b) → дефолт og_image.
5. Переводческий проход: msgstr выросли после makemessages (поля бота + 2 новые строки) — pl/ru/uk.
6. Housekeeping: `.env.bak*` в `.gitignore`; hero-кнопка «ZŁÓŻ ZAMÓWIENIE» открывает лид-попап, а не заказ — переименовать (напр. UMÓW SPRZĄTANIE); старые `.jpeg`/`.png` в media/ и static/images.
7. Telegram Mini App (web_app-кнопка + префилл услуги из воронки) — через ~3–7 дней реальной работы бота, по статистике конверсии воронки.

## Open (blockers, questions, known bugs)
- **Инцидент 2026-12-04:** сервер ~час полностью не отвечал (SSH/80/443/ping молчали со всех сетей), восстановлен ребутом из панели провайдера; контейнеры поднялись сами (`restart: unless-stopped`), сайт 200, бот цел. Причина не установлена — проверить график RAM в панели: если память была прижата билдом — перевести деплои кода на `restart web` (без build), если нет — инцидент хостера, при повторе тикет в поддержку с IP.
- Тексты бота (приветствие/автоответ) — черновики; владелец правит в админке без кода (Site Configuration → Telegram-бот лидов). Instagram-лиды не получают ссылку ретроактивно — только новые заезды синка.
- LCP-элемент не идентифицирован (PSI breakdown не снят); CSP report-only; Hardenize: нет CAA/DNSSEC, SPF/DMARC (домен почту не шлёт).
- `makemessages` локально требует `--ignore=./venv --ignore=./venv/*` (в дереве untracked Windows-venv); `compilemessages` заходит в venv — безвредно.
- Серверные `.env.bak.2026-12-01` и nginx `goldclean.bak.*` существуют (вне git).

## Decisions (why, at most 8)
- Owner deploys: assistant commits only; push/pull/restart run by the owner.
- Бот лидов — **opt-in** (deep-link): бот не может писать на телефон первым; SMS-шлюз и userbot отклонены (деньги/бан), LLM — цена и галлюцинации. Полный заказ живёт в калькуляторе сайта, в чате только квалификация.
- Язык лида = язык страницы заявки (Instagram → pl); тексты бота редактируются в `SiteConfiguration` без кода.
- Уведомление о пройденной воронке — один раз на лида (guard по `tg_state`); пересланный чат не перепривязывается (анти-пересылка токена).
- Rate limits на DB cache alias; webhook отвечает Telegram всегда 200 (иначе ретраи); секрет в заголовке `hmac.compare_digest`; answerCallbackQuery до обработки.
- Images: WebP on create only; `compress_media` для старых; manifest hashing prod-only; SRI на CDN.
- CSP report-only first, enforce via env после чистых логов.
- Python functions touched get type annotations (owner rule); comments and commit messages in Russian, chat in English.
