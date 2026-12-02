FROM python:3.12-slim
WORKDIR /workspace
COPY rag/requirements.txt /tmp/rag-requirements.txt
RUN pip install --no-cache-dir -r /tmp/rag-requirements.txt
COPY rag /workspace/rag
COPY assistant_tools /workspace/assistant_tools
ENV PYTHONPATH=/workspace
ENTRYPOINT ["python", "-m", "rag.cli"]
