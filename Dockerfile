FROM python:3.12-slim
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
# The app serves the committed pipeline output (catalog/); PDFs are not needed at runtime.
COPY catalog/ catalog/
COPY agent/ agent/
COPY webapp/ webapp/
ENV PORT=8000
EXPOSE 8000
CMD ["sh", "-c", "uvicorn webapp.backend.main:app --host 0.0.0.0 --port ${PORT}"]
