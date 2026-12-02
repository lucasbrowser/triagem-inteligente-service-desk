FROM python:3.12-slim
WORKDIR /app
# true = instala a reordenação local (fastembed/ONNX, ~230 MB + modelo baixado no 1º uso)
ARG INSTALL_RERANK=false
ENV FASTEMBED_CACHE_PATH=/models
COPY requirements.txt requirements-rerank.txt ./
RUN pip install --no-cache-dir -r requirements.txt \
 && if [ "$INSTALL_RERANK" = "true" ]; then pip install --no-cache-dir -r requirements-rerank.txt; fi
COPY app ./app
COPY kb ./kb
COPY evals ./evals
EXPOSE 8000
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
