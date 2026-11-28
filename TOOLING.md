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
| `just run-container` | Запустить `kop` в контейнере до завершения команды |
| `just test-container` | Запустить весь набор тестов на установленном wheel через `docker/docker-compose.testing.yml` |

Эти команды выполняются в `backend.yml` перед созданием релизного артефакта.
Для быстрого прогона модульных тестов на хосте используйте `just test`.

`just up local` запускает PostgreSQL, Redis и RabbitMQ с портами на
`127.0.0.1`. `just up development` запускает те же сервисы во внутренней сети.
`just ps`, `just logs`, `just stop`,
`just restart` и `just down` принимают имя окружения первым аргументом.
`just teardown` удаляет тома выбранного стека. Тестовый стек создаёт отдельные
временные сервисы и убирает их после прогона.

`just processes` запускает процессы из `Procfile` через Honcho. Пока в нём
команда `kop`.

## Конфигурация и секреты

`just init` создаёт [`.config/settings.toml`](.config/settings.toml.example)
и недостающие файлы `.secrets/pg_pwd.txt` и `.secrets/rabbitmq_pwd.txt`.
При первом запуске команда переносит параметры и пароль RabbitMQ из старого
`.config/compose.env`, а пароль PostgreSQL из `.config/pg_pwd.txt`. Существующие
файлы остаются на месте. Оба режима Compose для разработки используют
модель `Config`.

От высшего приоритета к низшему значения берутся из аргументов `Config(...)`,
вложенных переменных `APP__<РАЗДЕЛ>__<ПОЛЕ>`, выбранного TOML и значений по
умолчанию в Python. Например, `APP__DATABASE__PORT=54321 just up local` меняет
порт PostgreSQL.

Путь к TOML выбирается через `Config.load(path=...)`, затем через `CONFIG_FILE`,
затем используется `.config/settings.toml`, если он есть. Отсутствие явно
указанного файла считается ошибкой. Относительные пути к секретам вычисляются
от рабочего каталога.

Пароли хранятся в `.secrets/` по умолчанию. Для другого пути укажите
`password_file` в соответствующем разделе. Явный `password`, например из
`APP__DATABASE__PASSWORD`, имеет приоритет над чтением `password_file`.
В контейнеры пароли передаются через Docker Compose secrets. RabbitMQ читает
секрет при запуске и передаёт его штатному процессу через `RABBITMQ_DEFAULT_PASS`.
Параметры инициализации PostgreSQL и RabbitMQ применяются при создании нового
хранилища. Смена настроек сама по себе не меняет учётные данные в существующих
томах.
