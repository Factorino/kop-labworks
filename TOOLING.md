# Инструменты backend

`.python-version` выбирает Python для uv. Минимальная версия в
`pyproject.toml`, режим Ruff в `.ruff.toml` и режим mypy в `.mypy.ini`
согласованы с этой версией. `just sync` устанавливает инструменты из `uv.lock`.
После изменения зависимостей выполните `just lock` и включите lock-файл в diff.

| Команда | Настройки и результат |
| --- | --- |
| `just lint` | `.ruff.toml` задаёт правила и формат, `.mypy.ini` проверяет типы, `.importlinter` проверяет границы слоёв и разрешённые внешние зависимости |
| `just fix` | Применяет исправления и форматирование по `.ruff.toml` |
| `just test -m unit` | Pytest использует `.pytest.toml`, а `tests/conftest.py` ставит маркеры по каталогам `unit`, `integration` и `e2e` |
| `just cov` | Показывает покрытие строк и ветвей. Порог 80% задан в `.coveragerc` |
| `just check` | Линтеры, проверка типов и импортов, затем тесты с JUnit, XML и HTML в `reports/` |
| `just build` | uv собирает wheel и sdist в `dist/` по `pyproject.toml` |
| `just metrics` | Сначала запускает тесты. `scripts/metrics.py` читает XML-отчёты и записывает метрики в `reports/metrics.json` |

`backend.yml` запускает тесты на Python 3.12 и 3.13, аудит зависимостей через
`just audit` и сканирование runtime-образа Trivy. Тег `backend-vX.Y.Z` сверяется
с `pyproject.toml` и `CHANGELOG.md`. Wheel, sdist и образ публикует `publish.yml`.

`just bump` использует `.cz.release.toml` и обновляет `pyproject.toml`, `uv.lock`
и changelog. `just metrics <название> [--previous <ревизия>]` сохраняет снимок
и сводку в `docs/metrics/`. Git-метрики считаются от указанной ревизии или
предыдущего релиза backend. Workflow `metrics.yml` добавляет статистику CI.

## Границы зависимостей

Кастомный контракт в `scripts/import_contracts.py` находит внешние импорты,
которых нет в списках `.importlinter`. В `domain` разрешены стандартная
библиотека и `typing_extensions`. В `application` дополнительно разрешены
`pydantic` и `structlog`. Контракты начинают действовать при появлении модулей
слоя. Внутренние импорты проверяет отдельный контракт `layers`.

## Docker

`docker/Dockerfile` собирает wheel, добавляет тестовое окружение в отдельной
стадии и копирует окружение с runtime-зависимостями в итоговый образ.
`.dockerignore` пропускает в контекст сборки только входные файлы этих стадий.

| Команда | Результат |
| --- | --- |
| `just build-image` | Собрать `kop-backend:local` через `docker/docker-compose.yml` |
| `just run-container` | Запустить `kop-cli` в контейнере до завершения команды |
| `just test-container` | Запустить весь набор тестов на установленном wheel через `docker/docker-compose.testing.yml` |

Эти команды выполняются в `backend.yml` перед созданием релизного артефакта.
Для быстрого прогона модульных тестов на хосте используйте `just test`.

`just up local` запускает PostgreSQL, Redis и RabbitMQ с портами на
`127.0.0.1`. `just up development` запускает те же сервисы во внутренней сети.
`just ps`, `just logs`, `just stop`,
`just restart` и `just down` принимают имя окружения первым аргументом.
`just teardown` удаляет тома выбранного стека. Тестовый стек создаёт отдельные
временные сервисы и убирает их после прогона.

## HTTP API и доставка

Подготовьте инфраструктуру и схему. Затем запустите API, relay и воркеры
Telegram и VK через Honcho.

```sh
just init
just up local
just run db upgrade
just processes
```

`just processes api` запускает только API. Справка OpenAPI доступна
по адресу `http://127.0.0.1:8000/docs`. Фоновую доставку можно запускать
по отдельности через `kop-relay` и `kop-worker --channel telegram|vk`.
Укажите в `session.trusted_origins` адрес веб-клиента, если браузер открывает
его с другого origin.

## Служебный CLI

`just run` выводит справку. Команды можно вызвать через `just run …`,
`uv run --locked kop-cli …` или установленный `kop-cli`.
`--config <путь>` перед группой команд выбирает TOML-файл, а
`db` и `users` принимают собственный `--help`.

| Команда | Действие |
| --- | --- |
| `db upgrade [ревизия]` | Применить миграции до указанной ревизии, по умолчанию `head` |
| `db current` | Вывести текущую ревизию или `base` |
| `db downgrade <ревизия>` | Откатить схему до указанной ревизии. Для относительной ревизии используйте `db downgrade -- -1` |
| `db revision -m <описание> [--empty]` | Создать миграцию в исходном дереве. `--empty` пропускает сравнение схемы с PostgreSQL |
| `users create-admin --username <имя>` | Создать администратора |
| `users set-password --username <имя> [--unblock]` | Заменить пароль и завершить сессии аккаунта. `--unblock` снимает блокировку |

## Конфигурация и секреты

`just init` создаёт [`.config/settings.toml`](.config/settings.toml.example)
и недостающие файлы паролей PostgreSQL и RabbitMQ, CSRF-секрета и ключей
шифрования учётных данных каналов в `.secrets/`.
При первом запуске команда переносит параметры и пароль RabbitMQ из старого
`.config/compose.env`, а пароль PostgreSQL из `.config/pg_pwd.txt`. Существующие
файлы остаются на месте. Оба режима Compose для разработки используют
модель `Config`.

Группа разработки `configuration` нужна для `just init`. `python-dotenv`
читает старый `.config/compose.env`, а `tomli-w` записывает перенесённые
значения в TOML. Модель приложения загружает настройки через `pydantic-settings`.

От высшего приоритета к низшему значения берутся из аргументов `Config(...)`,
вложенных переменных `APP__<РАЗДЕЛ>__<ПОЛЕ>`, выбранного TOML и значений по
умолчанию в Python. Например, `APP__DATABASE__PORT=54321 just up local` меняет
порт PostgreSQL.

Путь к TOML выбирается через `Config.load(path=...)`, затем через `CONFIG_FILE`,
затем используется `.config/settings.toml`, если он есть. Отсутствие явно
указанного файла считается ошибкой. Относительные пути к секретам вычисляются
от рабочего каталога.

Настройки `database.pool` задают лимит SQLAlchemy-соединений на процесс.
По умолчанию пул сохраняет до 5 соединений и допускает ещё 10 при нагрузке.
Параметр переопределяется, например, через `APP__DATABASE__POOL__SIZE=8`.
Уведомления PostgreSQL используют отдельное соединение на каждый процесс
API и relay. Число процессов API задаёт `server.workers`. Без этого параметра
Uvicorn использует `WEB_CONCURRENCY` или запускает один процесс.

В `[service]` указываются имя проекта, заголовок OpenAPI, версия и окружение.
Версия по умолчанию берётся из установленного пакета `kop`. Флаг
`service.debug` показывает traceback при необработанной ошибке API.
Для `service.environment = "production"` отладка и автоперезапуск должны
быть выключены, а `session.cookie_secure` должен быть включён.

API, CLI, relay и worker пишут логи в stderr. По умолчанию используется JSON
с уровнем `INFO`. Для текстового вывода задайте `logging.json_format = false`
в TOML или `APP__LOGGING__JSON_FORMAT=false` в окружении. Уровень задаёт
`logging.level` или `APP__LOGGING__LEVEL`. Логи содержат имя, версию и
окружение сервиса. `logging.file_path` включает дополнительную запись в
JSON-файл с внешней ротацией. `database.echo` включает SQL-диагностику
на уровне `INFO` со скрытыми значениями параметров запросов.

Пароли хранятся в `.secrets/` по умолчанию. Для другого пути укажите
`password_file` в соответствующем разделе. Явный `password`, например из
`APP__DATABASE__PASSWORD`, имеет приоритет над чтением `password_file`.
В контейнеры пароли передаются через Docker Compose secrets. RabbitMQ читает
секрет при запуске и передаёт его штатному процессу через `RABBITMQ_DEFAULT_PASS`.
Параметры инициализации PostgreSQL и RabbitMQ применяются при создании нового
хранилища. Смена настроек сама по себе не меняет учётные данные в существующих
томах.

Для служебного CLI настройки `database.host` и `redis.host` по умолчанию
указывают на `127.0.0.1`. При переносе аккаунтов из draft используйте прежнее
значение `password.pepper_file` или `APP__PASSWORD__PEPPER`, если был настроен
pepper. Для отзыва сессий CLI должен обращаться к тому же Redis и к той же
логической базе `redis.db`, что и приложение.

Для существующих каналов сохраните прежние ключи шифрования. В
`security.credentials_keys_file` первая строка задаёт ключ для новых
записей. Остальные строки используются при чтении ранее записанных данных.
