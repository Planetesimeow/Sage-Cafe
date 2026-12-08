FROM python:3.12-slim-bookworm

ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 CAFE_PRACTICE_DB=/data/practice.sqlite3 CAFE_BIND_HOST=0.0.0.0 PORT=8080
WORKDIR /app
RUN apt-get update && apt-get install -y --no-install-recommends ca-certificates tzdata poppler-utils \
    && rm -rf /var/lib/apt/lists/* \
    && groupadd --gid 10001 cafe && useradd --uid 10001 --gid cafe --no-create-home cafe \
    && install -d -m 0700 -o cafe -g cafe /data
COPY requirements-cloud.txt ./
RUN pip install --no-cache-dir -r requirements-cloud.txt
COPY cafe_server.py cafe_admin.py ./
COPY public/ public/
COPY sage_cafe/ sage_cafe/
COPY practice_engine/ practice_engine/
COPY admissions/ admissions/
# Keep a private-umask checkout readable by the unprivileged application user.
RUN chmod -R a+rX /app
USER 10001:10001
VOLUME ["/data"]
EXPOSE 8080
HEALTHCHECK --interval=30s --timeout=5s --start-period=20s CMD python -c "import os, urllib.request; urllib.request.urlopen('http://127.0.0.1:'+os.environ['PORT']+'/healthz', timeout=3).close()"
ENTRYPOINT ["python","cafe_server.py","--cloud"]
