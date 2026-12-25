<div align="center">
  <h1>subpolare.ru</h1> 
</div>

This is the code base of my blog: https://subpolare.ru

I used the [vas3k.blog code](https://github.com/vas3k/vas3k.blog/blob/main/vas3k_blog) as a basis and edited it. Thank you very much, [vas3k](https://github.com/vas3k). 

☢️ _The code is not adapted at all so that someone can take it for themselves. Take it at your own risk and don't be surprised if I did something wrong._

## ⚙️ Tech details

**Backend:**
- Python 3.12+ with Django (versions in `pyproject.toml` / `poetry.lock`)
- PostgreSQL
- [Poetry](https://python-poetry.org/) as a package manager

**Frontend:**
- [htmx](https://htmx.org/)
- Mostly pure JavaScript (no webpack, no builders)
- No CSS framework

**Blogging part:**
- Markdown with a bunch of [custom plugins](common/markdown/plugins)

## 🌊 How to build

### 1. poetry

If you still decide to run my code, there are two ways. For the test, I recommend using `poetry`. Fisrt, you need to creat an empty PostgreSQL database. 

```
apt install postgresql 
createdb subpolare
```

Than you can install and run `poetry`. 

```
pip3 install poetry
poetry install
poetry run python3 manage.py migrate
poetry run python3 manage.py runserver 8000
```

Now you can open http://localhost:8000 and enjoy your own blog. Don't forget to create superuser to write your posts. 

```
poetry run python3 manage.py createsuperuser
```

### 2. Docker 

Build with BuildKit. The Python 3.12 slim image installs the main dependency
group from `pyproject.toml` and `poetry.lock` before copying application code.
Keep Poetry available for Makefile targets and `blog_previews`. Add new top-level
apps to the Dockerfile. Static sources come from `frontend/static`.

The [release workflow](.github/workflows/release.yml) writes its BuildKit cache
only on pushes to `main`. Pull requests can read these layers. Keep credentials,
uploads and database files outside the build. CI loads and tests one image,
checks its ID after transfer and publishes it to both mirrors by digest.

After both public mirrors pass `verify-mirrors`, the `finish` jobs run on RU
and then COM. Each host protects the live and rollback images. Only its installed
`/usr/local/libexec/release-care.py` can retire the older rollback tag recorded
at activation. A failed maintenance check warns without rolling back the site.
The deployment controller, SSH gateway, helper and workflow approvals are
installed separately by an administrator on both hosts before rollout.

The private, authenticated view counter acknowledgement carries the RU disk
usage percentage for the host monitor on COM. This optional field is absent
from public health responses. The deployment workflow relays a bounded status
word to COM so RU needs no messaging credentials.

There is another option for those who prefer Docker. 

```
docker compose -f docker-compose.production.yml build
docker compose -f docker-compose.production.yml up -d

docker compose -f docker-compose.production.yml exec blog_app python3 manage.py migrate
docker compose -f docker-compose.production.yml exec blog_app python3 manage.py collectstatic --noinput

docker compose -f docker-compose.production.yml exec blog_app python3 manage.py createsuperuser
```

Now the website on http://localhost:8000 is ready! But in order for the whole world to see it, you need to configure `nginx`. 

```
sudo apt update
sudo apt install -y nginx

sudo cp /srv/subpolare.blog/etc/nginx/subpolare.ru.conf /etc/nginx/sites-available/subpolare.ru.conf
sudo ln -s /etc/nginx/sites-available/subpolare.ru.conf /etc/nginx/sites-enabled/subpolare.ru.conf
sudo rm -f /etc/nginx/sites-enabled/default

sudo nginx -t
sudo systemctl enable nginx
sudo systemctl start nginx
```

If you don't enable HTTPS, you also need to do this. 

```
sudo apt install -y certbot python3-certbot-nginx
sudo certbot --nginx -d subpolare.ru -d www.subpolare.ru
```

That's how my blog started.

## Markdown-редактор постов

Существующая форма `/<тип>/<slug>/edit/` доступна только суперпользователю.
Она хранит исходный Markdown в `Post.text`; сохранение использует прежний
`Post.save()` и сброс `html_cache`. Комментарии, RSS, raw HTML и плагины блога
сохраняют прежний renderer. Скрытый пост через `?preview=1` теперь тоже доступен
только суперпользователю.

Основа — [vas3k.club, ревизия 2c8bb711](https://github.com/vas3k/vas3k.club/tree/2c8bb71126336106d46823144046837defc27960):
`frontend/static/js/common/markdown-editor.js`, `App.js` и vendored
`inline-attachment`. EasyMDE **2.20.0** взят из версии, зафиксированной в lock-файле
Клуба; готовые JS/CSS и MIT-лицензия лежат в `frontend/static/js/vendor/easymde/`.
SHA-512 npm-архива проверен по lock-файлу Клуба. Сборщик и npm install не нужны.

Отличия от Клуба:

- Обычные static-скрипты вместо ES modules/Vue/Webpack: у блога нет такой сборки.
- Загрузка идёт через закрытый `POST /editor/upload/` с CSRF. В Клубе upload code
  включён в общий шаблон `common/js.html`; в публичном блоге он остаётся на сервере.
  Прокси передаёт Pepic multipart `media`, параметр `code`, заголовок
  `Accept: application/json`, возвращает только `{"uploaded": "URL"}`.
- Только JPEG/PNG/WebP/GIF, до 14 МиБ: задача про изображения, а nginx уже
  ограничивает весь запрос 15 МиБ. Видео из панели Клуба не добавлялись.
- Независимые отметки файлов, замена диапазона вместо всего документа, timeout,
  ошибки и блокировка сохранения нужны для сохранности текста и параллельных
  загрузок. Неудачную отметку нужно удалить после повторной загрузки или отказа от неё.
- `POST /<тип>/<slug>/edit/preview/` рендерит несохранённый текст renderer'ом блога;
  кнопка preview Клуба проходит через сохранение формы. Здесь не меняются кеш,
  даты и счётчики. Предпросмотр изолирован в iframe: стили и специальные блоки
  сохранены, скрипты из raw HTML, формы и действия комментариев/кликеров отключены.
  Спойлеры и подсветку кода подключает родительская страница. Панель включает
  предпросмотр, две колонки и полноэкранный режим из существующей заготовки блога.

### Плеер Spotify

Внутри `[[[ … ]]]` вставь обычный адрес `open.spotify.com` отдельным абзацем.
Если до или после него есть текст, отдели его пустой строкой.

```markdown
[[[
Что я слушал в дороге.

https://open.spotify.com/album/0123456789ABCDEFGHIJKL

Продолжение статьи.
]]]
```

Замени пример на ссылку из Spotify. Поддерживаются треки, альбомы, плейлисты,
исполнители, подкасты и выпуски. Метки из ссылки при встраивании отбрасываются.
Плеер высотой 352 пикселя занимает ширину текста, как в
[Клубе](https://github.com/vas3k/vas3k.club/blob/cffb43127000000935576c0100941966cf2b8a18/templates/posts/embeds/iframe.html).
Проигрывание зависит от доступности Spotify и браузера читателя.

Обычный перенос строки внутри абзаца, текст рядом со ссылкой, несколько адресов
в одном абзаце, `[Spotify](адрес)`, `<адрес>` и `![](адрес)` плеер не создают.
Вне текстового блока разметка обрабатывается по прежним правилам.

### Автоматическая раскладка фотографий

Помести фотографии в один блок `{{{ … }}}` без классов. Подпись в квадратных
скобках остаётся под своим снимком. Пустые строки между фотографиями допустимы.

```markdown
{{{
![Утро](https://example.org/morning.jpg)
![В бухте](https://example.org/bay.jpg)
![На перевале](https://example.org/pass.jpg)
![Залив](https://example.org/gulf.jpg)
![Вечер](https://example.org/evening.jpg)
}}}
```

Фотографии идут в исходном порядке по три в ряд. Последние четыре делятся
на две пары, последние две остаются парой. Например, пять снимков дают
3 + 2, шесть — 3 + 3, семь — 3 + 2 + 2. Каждый ряд получает ту же разметку,
что и отдельный ручной блок с классом `.block-media__2` или `.block-media__3`
и фотографиями через пробел. Оформление фотографий и подписей одинаковое.

Одна фотография между блоками текста займёт всю ширину страницы. Достаточно
написать `![Подпись](https://example.org/photo.jpg)` отдельным абзацем.
Одиночное фото внутри `{{{ … }}}` снаружи текста ведёт себя так же. Внутри
`[[[ … ]]]` одиночные снимки остаются в пределах текста.

Явные классы и идентификаторы сохраняют прежнюю разметку, в том числе
`{{{.block-media__2`, `{{{.block-media__full`, `{{{.width-50` и `{{{.width-75`.
Видео, смешанные блоки, цитаты и изображения-ссылки сохраняют своё оформление.

### Цитаты с серой чертой

Начни строку с `% `. Чтобы объединить несколько абзацев под одной чертой,
оставь между ними строку с одним `%`.

```markdown
% Первый абзац.
%
% Второй абзац с **выделением**.
%
% Третий абзац.
```

В конце абзаца Enter сам добавит разделитель и начнёт новый абзац.
Повторный Enter на пустом абзаце завершит цитату. Без разделителя две
строки с `% ` останутся отдельными цитатами, даже если между ними пустая
строка. Кнопка «Цитата» по-прежнему вставляет `>` для текста по центру.

### Спойлеры и ссылки-кнопки

Кнопка с перечёркнутым глазом скрывает выделенный фрагмент. Если выделено
несколько строк, каждая непустая строка раскрывается отдельно. Без выделения
кнопка начинает сворачиваемый блок. Enter продолжает блок, повторный Enter
на пустой строке завершает его. Первую строку с `#` можно опустить, тогда
заголовком будет «Спойлер». Старый синтаксис `[? пояснение ?]` по-прежнему
показывает вопросительный знак.

```markdown
Ответ на вопрос — >!42!<.

>! # Как я считал
>!
>! Первый абзац с **выделением**.
>!
>! Второй абзац.

[.button Читать статью](/blog/microscope/)
[.button.button-small.button-blue Телеграм](https://t.me/subpolare_blog)
```

Для ссылки нажми на цепочку, введи адрес и подпись. Перед подписью можно
поставить `.button` и добавить размер (`.button-small`, `.button-big`) или
цвет (`.button-blue`, `.button-red`, `.button-inverted`). Между классами
пробелов нет, перед текстом нужен пробел. В предпросмотре спойлеры работают,
переходы по внешним ссылкам заблокированы.

Разметка, стили и команды редактора адаптированы из
[vas3k.club](https://github.com/vas3k/vas3k.club/tree/cffb43127000000935576c0100941966cf2b8a18)
([MIT](frontend/static/js/vendor/vas3k-club/LICENSE)). Блочные спойлеры
поддерживаются и внутри `[[[ … ]]]` блога.

### Настройка и локальная проверка владельцем

Новые переменные `PEPIC_UPLOAD_URL` и `PEPIC_UPLOAD_CODE` в `.env.example` пустые.
`.env` исключён из Git. URL хранилища отсутствовал в настройках этого репозитория;
для указанного владельцем хранилища задайте
`PEPIC_UPLOAD_URL=https://media.subpolare.ru/upload/multipart/` только после
подтверждения адреса. Код доступа задаётся владельцем в серверном окружении или
серверном `.env`; не добавляйте его в Git, HTML/JS и команды с литералом секрета.
Без этих настроек редактор и preview работают, загрузка отвечает понятной ошибкой 503.

Для обычного локального запуска используйте отдельный тестовый PostgreSQL
и `POSTGRES_DB`, `POSTGRES_USER`, `POSTGRES_PASSWORD`, `POSTGRES_HOST`,
`POSTGRES_PORT`, описанные в `subpolare/settings.py`. `DATABASE_URL` не читается.
При запуске через Poetry `.env` автоматически не загружается: экспортируйте
переменные в окружение процесса. `DEBUG=true` включает dev-режим.

```sh
poetry install
poetry run python3 manage.py migrate
poetry run python3 manage.py createsuperuser
poetry run python3 manage.py runserver 127.0.0.1:8000
```

В `/godmode/` создайте тестовый пост, затем откройте его `/edit/`. Проверьте
форматирование, `[[[...]]]`, `{{{...}}}`, `[? ... ?]`, raw HTML, preview и сохранение.
Для загрузки выберите картинку скрепкой, перетащите файл и вставьте изображение
из буфера; во время загрузки сохранение заблокировано. Проверьте ошибку сети,
повторную загрузку и сохранность текста. Без входа и с обычным пользователем
редактирование, preview и upload должны возвращать 403; скрытый пост с
`?preview=1` — 404. В тестах upload всегда подменён; вызов настроенного реального
URL вручную действительно загрузит файл в хранилище.

Полный набор автоматических тестов без БД, контейнеров и сетевых запросов:

```sh
poetry run python3 manage.py test --settings=subpolare.test_settings
node --test frontend/tests/post-editor.test.cjs
node --check frontend/static/js/post-editor.js
node --check frontend/static/js/vendor/inline-attachment/core.js
node --check frontend/static/js/vendor/inline-attachment/codemirror4.js
git diff --check
```

Тесты проверяют маршруты, суперпользователя, CSRF, plugins/raw HTML, отсутствие
записи при preview, обычный путь сохранения, контракт и ошибки Pepic, параллельные
загрузки и сохранность Markdown. База в test settings отключена; фактическая запись
в PostgreSQL этими тестами не проверяется.

### Выпуск на RU и COM

Согласованные изменения публикуются в `main`. GitHub Actions проверяет образ и выкладывает один digest на оба зеркала. Порядок выпуска, проверок и совместимых миграций описан в [проектном скилле](.agents/skills/deploy/SKILL.md).

## Карта статей

После «Обо мне» главная показывает физическую карту с точками статей. Данные
Natural Earth и Leaflet 1.9.4 лежат локально: ключи API, тайлы, внешний геокодер
и frontend-сборка не нужны. До приближения к карте загружается только маленький
загрузчик; без JavaScript или при ошибке остаётся список статей.

Управление: `/godmode/map/mapmarker/`, раздел **Map → Точки**. Доступ имеет
только активный superuser с `is_staff`. Нажатие на свободное место обзорной карты
открывает добавление с координатами, на точку — редактирование. В форме можно
найти город, передвинуть точку, выбрать статью, цвет и превью. Изменения карты
попадают в БД только после «Сохранить». Одна статья — одна точка. Публичная карта
исключает выключенные точки, черновики, будущие и закрытые статьи; учитывает язык
сайта, но не флаг показа статьи в основной ленте.

Жёлтые места: `/godmode/map/mapplace/`, раздел **Map → Жёлтые точки**, с теми же
правами доступа. Название, широту и долготу можно ввести вручную или выбрать
координаты на карте. Необязательная заметка (до 500 символов) показывается вместе
с названием при наведении, фокусе с клавиатуры или нажатии на точку. Выключенные
места не попадают в публичный `/map/places/`. Миграции `0002_mapplace` и
`0003_seed_places` создают таблицу и добавляют 37 мест; повторяющиеся Токио и
Осака объединены, Идзу обозначает полуостров, Молдино — село в Тверской области.
Для стран, морей и регионов выбраны условные точки внутри их территории.

Превью — квадрат WebP 128×128 до 20 КБ, хранится в БД. Режим «Из статьи» сохраняет
снимок `Post.main_image()` при сохранении точки. Действие «Обновить превью из
статьи» в списке обновляет такие снимки; режим «Своё» оно пропускает. Исходники
не сохраняются и не передаются посетителям. При ошибке используется заглушка,
а godmode показывает предупреждение.

`MAP_IMAGE_ALLOWED_HOSTS` задаётся в серверном окружении: точные имена хостов
через запятую, без схемы, пути и wildcard; по умолчанию `i.subpolare.ru`.
Например, `MAP_IMAGE_ALLOWED_HOSTS=i.subpolare.ru,images.example.org`.
Скачивание разрешено только по HTTPS:443, без редиректов, прокси и непубличных IP.
Ограничения: 8 МиБ, 24 Мп, 12000 px по стороне; DNS до 3 с, транспорт до 8 с
с таймаутом отдельной операции до 3 с. Добавлять хост нужно только при доверии
к его содержимому. Свой файл загружается непосредственно в форму точки.

### Данные и обновление статики

Использованы `ne_50m_land.geojson`, `ne_50m_lakes.geojson`,
`ne_50m_rivers_lake_centerlines.geojson` и `ne_50m_populated_places.geojson`, а также координаты из
`ne_10m_populated_places_simple.geojson` из
[Natural Earth, ревизия ca96624](https://github.com/nvkelso/natural-earth-vector/tree/ca96624a56bd078437bca8184e78163e5039ad19/geojson).
Natural Earth разрешает использование и изменение этих данных как
[public domain](https://www.naturalearthdata.com/about/terms-of-use/).
В подготовленных слоях суши, 412 озёр и 62 участков крупнейших рек нет атрибутов;
реки отбираются по `scalerank <= 2` и рисуются линией 0,65 px с прозрачностью 0,22.
У 1251 города остаются координаты, русское/английское название, ранг и население;
12 точек малых океанских островов скрыты, но доступны для поиска в редакторе.
Ещё 1239 небольших городов добавлены в тот же JSON только координатами с флагом
`secondary`: они на 15% меньше, с непрозрачностью 0,32 вместо 0,6. Они не участвуют
в поиске по названию. При подготовке выбираются города с населением 1000–150000
по данным источника, без близких повторов (в пределах 0,15° по обеим осям).
Координаты округлены до трёх знаков. Государственных границ нет.
Карта использует `L.CRS.EPSG4326`: обычные города показаны тусклыми точками без
подписей. Их радиус плавно растёт от 1,1 до 3 px при приближении; диаметр жёлтых
мест — от 5 до 10 px, превью статей — от 44 до 72 px. В светлой теме посещённые места
окрашены в тёплый оранжевый `#C76A24`, в тёмной — жёлтый `#F2C94C`. Эти места заменяют
совпадающие фоновые точки. Единственный мир ограничен долготами ±180° и широтами
±90°. Начальный обзор на большом экране вмещает весь мир, на мобильном — статьи.
Leaflet взят из официального npm-архива 1.9.4; BSD-2-Clause лицензия сохранена
в `frontend/static/map/leaflet-1.9.4/LICENSE`. Вид колец основан на
[референсе vas3k.club](https://github.com/vas3k/vas3k.club/blob/master/frontend/static/css/components/people.css).

Воспроизводимая подготовка с проверкой SHA-256 исходников:

```sh
poetry run python utils/prepare_map_assets.py
# Без сети: каталог содержит пять исходных GeoJSON и leaflet-1.9.4.tgz
poetry run python utils/prepare_map_assets.py --source-dir /path/to/downloads
# Только координаты городов, без пересборки геометрии и Leaflet:
poetry run python utils/prepare_map_assets.py --cities-only --source-dir /path/to/downloads
# После изменений JS/CSS (также обновляет hash в URL и проверяет лимит 325 000 байт):
poetry run python utils/prepare_map_assets.py --pack-only
```

Готовые JSON, JS, CSS, `.gz` и `manifest.json` нужно включать в один коммит.
Приложение никогда не скачивает Natural Earth или Leaflet во время работы.
Шаблоны используют версию из manifest; после обновления ресурсов перезапустите
приложение, чтобы сбросить кеш версии. Nginx уже отдаёт `frontend/static/`
с `gzip_static on`; добавлен `gzip_vary on`. `tmp/static/` не редактируется.

### Проверки и применение владельцем

```sh
poetry run python manage.py test --settings=subpolare.test_settings
node --test frontend/tests/*.test.cjs
node --check frontend/static/map/loader.js
node --check frontend/static/map/map.js
node --check frontend/static/js/post-editor.js
git diff --check
```

Для отдельных интеграционных тестов нужен **одноразовый PostgreSQL**, пользователь
с правом создания БД и Python 3.12 (на нём выполнена приёмка). Экспортируйте
`MAP_TEST_HOST`, `MAP_TEST_PORT`, `MAP_TEST_USER`, `MAP_TEST_PASSWORD`, `MAP_TEST_DB`;
значения по умолчанию описаны в `subpolare/integration_test_settings.py`.
Тесты создают и удаляют `test_subpolare_map`, не подключайте их к рабочему кластеру.

```sh
poetry run python manage.py test posts.integration_tests map.integration_tests --settings=subpolare.integration_test_settings --noinput
```

Перед запуском обновлённого приложения примените новую миграцию на нужной БД:

```sh
poetry run python manage.py migrate
# Либо для существующей production-конфигурации:
docker compose -f docker-compose.production.yml exec blog_app python3 manage.py migrate
```

Затем перезапустите приложение, проверьте `nginx -t` и примените конфигурацию
nginx обычным способом. Статика отдаётся из исходного каталога, отдельной npm
сборки нет. При необходимости отката Python-кода таблицу карты можно оставить;
обратная миграция удаляет точки и их превью. Автоматический деплой не выполнялся.

Замеры, выполненные проверки, ограничения ручной приёмки и скриншоты находятся
в [отчёте по карте](docs/map-acceptance.md).
