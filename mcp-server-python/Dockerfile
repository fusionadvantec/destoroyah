FROM python:3.12-slim

WORKDIR /app

# pip trust config (เผื่อ network เดียวกับที่เจอปัญหา SSL ใน Node ก่อนหน้า)
# RUN apt-get update && apt-get install -y --no-install-recommends curl && rm -rf /var/lib/apt/lists/*
RUN pip config set global.trusted-host "pypi.org files.pythonhosted.org pypi.python.org"

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt && \
    pip install --no-cache-dir fastapi uvicorn openai

COPY src ./src

WORKDIR /app/src

EXPOSE 8088

# default: รัน HTTP mode (สำหรับ Ollama)
# ถ้าจะใช้กับ Claude Desktop ให้รัน: python mcp_server.py แทน (stdio mode)
CMD ["uvicorn", "main:app", "--host", "0.0.0.0", "--port", "8088"]
