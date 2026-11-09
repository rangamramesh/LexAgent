FROM python:3.12-slim
WORKDIR /app
COPY pyproject.toml README.md ./
COPY lexagent ./lexagent
COPY app ./app
RUN pip install --no-cache-dir -e ".[ui]"
EXPOSE 8000 8501
CMD ["lexagent", "serve", "--host", "0.0.0.0"]
