# Инструменты web-client

`.node-version` выбирает Node.js 24 для локальной работы и CI. Минимальная
версия Node.js указана в `engines` в `package.json`. `just sync` запускает
`npm ci`, а `just lock` обновляет `package-lock.json` после изменения зависимостей.

| Команда                 | Настройки и результат                                                                                    |
| ----------------------- | -------------------------------------------------------------------------------------------------------- |
| `just run`              | Vite на `127.0.0.1:5173` по `vite.config.ts`                                                             |
| `just lint`, `just fix` | Проверка и исправление формата по `.prettierrc.yaml`, игнорируемые файлы перечислены в `.prettierignore` |
| `just build`            | TypeScript проверяет `tsconfig.json`, затем Vite собирает `dist/`                                        |
| `just check`            | Проверка формата и сборка теми же командами, что в `.github/workflows/web-client.yml`                    |
| `just preview`          | Просмотр сборки на `127.0.0.1:4173`                                                                      |
| `just archive`          | Упаковка уже проверенной сборки в `web-client.tar.gz`                                                    |

Псевдоним `@/` указывает на `src/`. При его изменении синхронизируйте
`paths` в `tsconfig.json` и `resolve.alias` в `vite.config.ts`.

Для работы с запущенным API скопируйте `.env.example` в `.env.local` и
укажите `KOP_API_TARGET`. Сервер разработки и `just preview` отправляют
запросы `/api/…` на этот адрес со снятым префиксом `/api`. Для статической
сборки маршрут `/api/` настраивается на стороне сервера размещения.

## Docker

`docker/Dockerfile` собирает клиент с помощью Node.js и переносит `dist/` в
образ Nginx. Правила маршрутов и кеширования хешированных файлов заданы в
`docker/default.conf`. `.dockerignore` перечисляет входные файлы сборки.

| Команда              | Результат                                       |
| -------------------- | ----------------------------------------------- |
| `just build-image`   | Собрать `kop-web-client:local`                  |
| `just check-image`   | Проверить конфигурацию Nginx в собранном образе |
| `just run-container` | Открыть статическую сборку на `127.0.0.1:8080`  |

В CI сборка образа и проверка Nginx предшествуют созданию релизного архива.

## Релиз и обслуживание

`just bump --dry-run` показывает следующую версию. `just bump --yes` обновляет
`package.json`, `package-lock.json` и `CHANGELOG.md` через `.cz.release.toml`.
Тег `web-client-vX.Y.Z` ставится после ревью и слияния. По тегу публикуются
архив и образ Nginx. `just audit` проверяет npm-зависимости, а `just clean`
удаляет `dist/` и локальный архив.
