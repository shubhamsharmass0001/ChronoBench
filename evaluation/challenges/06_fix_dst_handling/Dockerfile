FROM python:3.12-slim
WORKDIR /workspace
RUN pip install --no-cache-dir tzdata
COPY starter/ ./
CMD ["python", "solution.py"]
