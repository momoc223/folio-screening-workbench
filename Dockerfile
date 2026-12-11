FROM python:3.12-slim
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1 SCREENING_HOME=/var/lib/folio
WORKDIR /opt/folio
COPY deploy/requirements-linux-py312.txt /tmp/requirements.txt
RUN pip install --no-cache-dir -r /tmp/requirements.txt && groupadd --gid 10001 folio && useradd --uid 10001 --gid folio --no-create-home folio && install -d -o folio -g folio /var/lib/folio
COPY pyproject.toml LICENSE ./
COPY src ./src
RUN pip install --no-cache-dir --no-deps .
USER 10001:10001
CMD ["uvicorn","screener.web.app:app","--host","0.0.0.0","--port","8000","--no-access-log","--no-proxy-headers"]
