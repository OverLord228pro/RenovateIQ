FROM python:3.14-slim

ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
WORKDIR /app

COPY requirements.txt requirements-web.txt ./
RUN pip install --no-cache-dir -r requirements-web.txt

COPY renovateiq ./renovateiq
COPY designer ./designer
COPY estimator ./estimator
COPY inspector ./inspector
COPY engine.py language_service.py renovateiq_materials.json ./
COPY examples/defense ./examples/defense

RUN groupadd --system app && useradd --system --gid app app
USER app

EXPOSE 8000
CMD ["python", "-m", "uvicorn", "renovateiq.web:app", "--host", "0.0.0.0", "--port", "8000"]
