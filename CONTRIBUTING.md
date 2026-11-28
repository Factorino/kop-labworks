# Разработка и релизы

## Рабочие копии

`master` хранит общие настройки и правила. `backend` и `web-client` начинаются
от `master` и служат основными ветками компонентов. Исходники, зависимости и
команды сборки каждого компонента находятся в его ветке.

После клонирования репозитория с опубликованными ветками:

```sh
git switch backend
git worktree add --track -b web-client .worktrees/web-client origin/web-client
uvx --from pre-commit==4.7.0 pre-commit install
git worktree list
```

В основной копии выполняйте команды для `backend`, в `.worktrees/web-client` —
для клиента. При необходимости открыть `master` одновременно выполните
`git worktree add .worktrees/master master` из основной копии. `pre-commit`
устанавливает хуки один раз в общий каталог Git. При запуске хук читает
`.pre-commit-config.yaml` текущей копии. Для установки нужен uv.

Чтобы перейти со старой локальной настройки, сначала проверьте
`git config --local --get core.hooksPath`. Если команда показывает `.githooks`,
снимите эту настройку командой `git config --local --unset core.hooksPath`,
затем установите хуки штатной командой выше.

| Проверка | Локально | В GitHub Actions |
| --- | --- | --- |
| Синтаксис, окончания строк, пробелы и конфликты слияния | Хук `pre-commit` проверяет индекс. Команда `uvx --from pre-commit==4.7.0 pre-commit run --all-files` проверяет все отслеживаемые файлы | `.github/workflows/files.yml` |
| Conventional Commits | Хук `commit-msg` из `.pre-commit-config.yaml` | `.github/workflows/commits.yml` проверяет коммиты и заголовок PR |
| Python и lock-файл | Ruff, mypy, Import Linter и `uv lock --check` при коммите. Pytest при отправке изменений backend | `.github/workflows/files.yml` проверяет файлы, `backend.yml` запускает полный набор |
| Проверки компонента | `just sync`, затем `just check` в его рабочей копии | `.github/workflows/backend.yml` или `.github/workflows/web-client.yml` |

Формат файлов задаёт `.editorconfig`. Правила LF и исключение для переносов
Markdown согласованы с `.gitattributes` и `.pre-commit-config.yaml`. Настройки
языковых инструментов и команды каждой ветки описаны в её `TOOLING.md`.
`just hooks` устанавливает хуки, `just pre-commit` проверяет отслеживаемые
файлы, а `just audit` проверяет зависимости выбранного компонента.

## Заявки и ревью на GitHub

Формы ошибки и предложения находятся в `.github/ISSUE_TEMPLATE/`, а шаблон PR
в `.github/pull_request_template.md`. `CODEOWNERS` задаёт, кому GitHub отправляет
запрос на ревью. После подключения `origin` сверьте у указанного владельца
доступ на запись в репозиторий.

`.github/dependabot.yml` задаёт экосистемы и целевые ветки. Лимиты PR обновлений
версий равны нулю до согласования автоматических PR. PR исправлений безопасности
управляются отдельной настройкой репозитория GitHub.

## Задачи и слияние

1. Обновите ветку компонента через `git pull --ff-only` и создайте рабочую ветку,
   например `feat/kop-123-publish-post`. Если задача затрагивает оба компонента,
   используйте две ветки с разными именами и один номер задачи.
2. Коммиты и заголовки PR оформляйте по Conventional Commits. Пример
   `feat(posts): add draft publication (KOP-123)`. Локальный хук проверяет
   сообщения коммитов, GitHub Actions проверяет сообщения и заголовок PR.
3. Запустите проверки своей ветки из таблицы, откройте PR и свяжите его с задачей.
   После успешных проверок используйте **Squash and merge**. Сохраните номер
   задачи в итоговом сообщении и удалите рабочую ветку после слияния.
4. Общую настройку изменяйте через PR в `master`. Затем откройте PR из
   `master` в каждую ветку компонента и используйте **Create a merge commit**,
   чтобы обе ветки унаследовали одну и ту же ревизию общих файлов.

### Защита веток на GitHub

Включите merge commits и squash merge в настройках репозитория. После первого
прогона проверок настройте правила для `master`, `backend` и `web-client`.
Требуйте PR и успешные проверки, запретите force push и удаление веток.
В `backend` и `web-client` оставьте проверку актуальности относительно базовой
ветки выключенной. Это позволяет открыть PR напрямую из общего `master`.
Примените правила к администраторам, если план GitHub поддерживает эту настройку.

| Ветка | Обязательные проверки |
| --- | --- |
| `master` | `files`, `commits` |
| `backend` | `files`, `commits`, `backend` |
| `web-client` | `files`, `commits`, `web-client` |

[Настройка защиты веток](https://docs.github.com/en/repositories/configuring-branches-and-merges-in-your-repository/managing-protected-branches/managing-a-branch-protection-rule)

## Релизы и этапы

Компоненты версионируются независимо. Теги аннотированные, с тройкой
`MAJOR.MINOR.PATCH` и префиксом `backend-v` или `web-client-v`.

1. Создайте ветку релиза от нужного компонента и запустите `just bump --dry-run`.
   Commitizen читает типы коммитов после предыдущего тега компонента. Для
   первого выпуска уже подготовлен раздел `0.1.0` в `CHANGELOG.md`.
2. Выполните `just bump --yes` для следующей версии. Команда обновляет
   манифест, lock-файл и `CHANGELOG.md` без коммита и тега. Проверьте полученный
   diff и изменения, которые войдут в релиз. После ревью оформите коммит
   `bump: version A.B.C -> X.Y.Z` и PR в ветку компонента.
3. После слияния и успешного CI поставьте тег на проверенный коммит.

   ```sh
   git tag -a backend-v0.1.0 <sha> -m 'Release backend 0.1.0'
   git push origin refs/tags/backend-v0.1.0
   ```

4. Workflow сверяет тег с манифестом и веткой, публикует образ компонента
   в GHCR и создаёт GitHub Release с разделом из `CHANGELOG.md`. К релизу
   прикладываются wheel и sdist для `backend` либо архив `dist/` для `web-client`.

Для совместной демонстрации запишите в отчёте два тега или SHA проверенной пары
сборок. При завершении этапа поставьте тег `stage/backend/<этап>` на проверенный
коммит `backend`. Его отправка запускает замер метрик и сохраняет отчёт в
артефактах Actions. Workflow `Backend metrics` также запускается по релизному
тегу и вручную на выбранной ревизии backend. На своей машине используйте
`just metrics` для разового замера или `just metrics <название>` для JSON и
сводки в `docs/metrics/`.
