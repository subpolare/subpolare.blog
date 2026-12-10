---
name: deploy
description: Деплой subpolare.ru и зеркала subpolare.com — GitHub Actions после слияния в main, проверка CI и результата на двух серверах.
---

# Деплой subpolare

Локальный репозиторий: `/Users/subpolare/Desktop/Personal/subpolare`.
GitHub: `git@github.com:subpolare/subpolare.blog.git` (на серверах допустим HTTPS этого же репозитория).

| Назначение | SSH | Каталог | Production Compose | Сайт |
|---|---|---|---|---|
| Источник публикаций, RU | `ssh blog` | `/srv/subpolare.blog/` | `docker-compose.production.yml` | `https://subpolare.ru/` |
| Зарубежное зеркало, COM | `ssh netcup` | `/srv/subpolare.blog/` | `docker-compose.mirror.yml` | `https://subpolare.com/` |

Compose-проект на обоих серверах — `subpolareblog`; перед изменениями сверь labels работающих контейнеров. Pepic расположен в `/srv/pepic` на обоих серверах. Устройство каналов и проверки описаны в `etc/mirror-operations.md`.

## Штатный релиз

Проверь ветку, состав изменений, отсутствие секретов и `git diff --check`. Публикуй согласованные изменения через pull request в `main`; дождись успешного CI и слей PR. Pull request запускает CI. После push в `main` GitHub Actions собирает образ, проверяет Docker-контекст, JavaScript, Django и интеграции с PostgreSQL 15, затем публикует проверенный образ в GHCR.

Дождись завершения проверки, публикации и выкладки в [GitHub Actions](https://github.com/subpolare/subpolare.blog/actions/workflows/release.yml). Выпуски сериализованы. Обе машины проверяют SHA ветки и скачивают один digest. Сначала применяются миграции COM, затем обновляются приложение и фоновые сервисы RU и COM, выполняется сверка медиа и проверка обоих доменов. Локальные изменения на сервере останавливают релиз. Автоматически разрешены миграции без операций и добавление nullable-поля без уникального ограничения. Для остальных нужен согласованный порядок миграции зеркала.

При сбое посмотри первый упавший шаг и версии на обоих серверах. Исправление выпускай новым коммитом. Если причина временная и SHA всё ещё вершина main, повтори failed jobs. Частично применённые миграции требуют проверки истории Django на обеих базах. Ручной rollback, force push, удаление томов и глобальная очистка Docker не входят в релиз.

Конфигурация CI находится в .github/workflows/release.yml, порядок выкладки — в ops/release.sh. На обоих серверах Actions подключается как blog-release с отдельным ключом для каждого зеркала. SSH запускает /usr/local/libexec/blog-deploy-ssh, а этот обработчик вызывает установленный администратором /usr/local/libexec/blog-deploy с утверждённым серверным Compose. Изменения установленного обработчика и Compose проводят отдельно в рамках разрешённого обслуживания. Репликация и аварийное восстановление описаны в etc/mirror-operations.md.
