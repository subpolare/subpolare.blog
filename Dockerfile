FROM python:3.12-slim-bookworm

ENV PIP_DISABLE_PIP_VERSION_CHECK=true \
    PYTHONDONTWRITEBYTECODE=1

# OpenSSH needs a passwd entry for the numeric user of media sync and the tunnel.
RUN apt-get update \
    && apt-get install --no-install-recommends -yq \
      make postgresql-client-15 \
      openssh-client rsync inotify-tools \
    && rm -rf /var/lib/apt/lists/* \
    && groupadd --gid 1000 blog \
    && useradd --uid 1000 --gid blog --create-home --no-log-init --shell /usr/sbin/nologin blog

# Makefile and blog_previews use Poetry at runtime. Isolate its dependencies
# from the application's locked versions, including requests and setuptools.
RUN python -m pip install --no-cache-dir --no-compile poetry==2.4.1 \
    && python -m venv /opt/venv
ENV VIRTUAL_ENV=/opt/venv \
    PATH="/opt/venv/bin:${PATH}" \
    POETRY_VIRTUALENVS_CREATE=false

WORKDIR /app
COPY pyproject.toml poetry.lock ./
RUN --mount=type=cache,id=blog-poetry,target=/root/.cache/pypoetry,sharing=locked \
    poetry install --only main --no-root --no-interaction --no-ansi \
    && python -m pip check

COPY frontend/static/ frontend/static/
COPY frontend/html/ frontend/html/
COPY clickers/ clickers/
COPY comments/ comments/
COPY common/ common/
COPY map/ map/
COPY mirrors/ mirrors/
COPY posts/ posts/
COPY rss/ rss/
COPY subpolare/ subpolare/
COPY users/ users/
COPY utils/ utils/
# Exercised by mirrors.tests in the same image that goes to production.
COPY etc/ssh/mirror-media-receive.py etc/ssh/
COPY Makefile manage.py LICENSE.md ./

CMD ["make", "docker-run-production"]
