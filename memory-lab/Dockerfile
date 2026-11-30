FROM python:3.12-slim

ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1 LISTEN_HOST=0.0.0.0
WORKDIR /opt/coursework
COPY --chown=10001:10001 prototype/ ./prototype/
USER 10001:10001

CMD ["python", "-m", "prototype.adapter"]
