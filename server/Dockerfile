FROM python:3.13-slim

ARG VERSION=dev
ENV IZLEK_SERVER_VERSION=$VERSION PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1

WORKDIR /app
COPY pyproject.toml ./
COPY izlek_server ./izlek_server
RUN pip install --no-cache-dir --root-user-action=ignore . \
    && useradd --uid 10001 --no-create-home izlek \
    && install -d -o izlek -g izlek -m 700 /data

USER izlek
VOLUME /data
EXPOSE 8095
HEALTHCHECK --interval=30s --timeout=5s --start-period=20s --start-interval=1s \
    CMD ["python", "-m", "izlek_server", "healthcheck"]
ENTRYPOINT ["python", "-m", "izlek_server"]
CMD ["serve"]
