FROM python:3.12-slim
WORKDIR /code
ENV PYTHONPATH=/code PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 \
    HF_HOME=/model-cache
COPY apps/api/requirements.txt /tmp/api-requirements.txt
COPY rag/requirements.txt /tmp/rag-requirements.txt
RUN pip install --no-cache-dir -r /tmp/api-requirements.txt -r /tmp/rag-requirements.txt
RUN groupadd --system query && useradd --system --gid query --home-dir /home/query --create-home query \
    && mkdir /model-cache && chown query:query /model-cache
COPY apps/api/app/__init__.py apps/api/app/auth.py apps/api/app/security.py apps/api/app/tenant.py apps/api/app/query_main.py apps/api/app/query_routes.py apps/api/app/query_service.py apps/api/app/conversation_service.py apps/api/app/conversation_routes.py /code/app/
COPY assistant_tools /code/assistant_tools
COPY rag /code/rag
USER query
EXPOSE 8001
CMD ["uvicorn", "app.query_main:app", "--host", "0.0.0.0", "--port", "8001", "--no-access-log"]
