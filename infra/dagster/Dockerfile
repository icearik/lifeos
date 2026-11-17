FROM python:3.12-slim
WORKDIR /workspace
COPY orchestration/requirements.txt /tmp/orchestration-requirements.txt
COPY apps/api/requirements.txt /tmp/api-requirements.txt
RUN pip install --no-cache-dir -r /tmp/orchestration-requirements.txt -r /tmp/api-requirements.txt
ENV PYTHONPATH=/workspace/apps/api:/workspace/orchestration:/workspace
ENV DAGSTER_HOME=/workspace/.dagster
EXPOSE 3000
CMD ["dagster", "dev", "-h", "0.0.0.0", "-p", "3000", "-m", "lifeos_orchestration.definitions"]
