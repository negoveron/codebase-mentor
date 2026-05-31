FROM python:3.11-slim

WORKDIR /app

# tree-sitter necesita gcc para compilar las gramáticas
RUN apt-get update && apt-get install -y \
    gcc g++ curl \
    && rm -rf /var/lib/apt/lists/*

# dependencias primero (capa cacheada)
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# código de la app
COPY . .

EXPOSE 8090

# --reload para hot-reload durante desarrollo
CMD ["uvicorn", "api.main:app", "--host", "0.0.0.0", "--port", "8090", "--reload"]