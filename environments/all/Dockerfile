FROM ubuntu:24.04

ENV DEBIAN_FRONTEND=noninteractive
RUN apt-get update && apt-get install -y --no-install-recommends \
    python3 python3-venv python3-pip \
    libreoffice-impress libreoffice-writer libreoffice-calc \
    poppler-utils pandoc zip unzip \
    fonts-noto-cjk fontconfig \
    git ca-certificates \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /opt/skill-tests
COPY environments/python/requirements.lock /tmp/requirements.lock
RUN python3 -m venv /opt/venv \
    && /opt/venv/bin/pip install --upgrade pip \
    && /opt/venv/bin/pip install -r /tmp/requirements.lock \
    && /opt/venv/bin/playwright install --with-deps chromium

ENV PATH="/opt/venv/bin:$PATH"
ENV PYTHONPATH="/opt/skill-tests/runner"
COPY . /opt/skill-tests
CMD ["bash", "-lc", "python -m skill_tests fetch && python -m skill_tests run --offline"]
