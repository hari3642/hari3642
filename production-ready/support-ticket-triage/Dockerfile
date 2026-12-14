FROM python:3.12-slim
WORKDIR /app
COPY app.py routing_core.py ./
RUN mkdir /data && chown 10001:10001 /data
USER 10001:10001
ENV PORT=8000 TICKET_DB=/data/tickets.sqlite3 PYTHONDONTWRITEBYTECODE=1
EXPOSE 8000
CMD ["python", "app.py"]
