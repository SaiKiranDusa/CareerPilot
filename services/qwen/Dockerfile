FROM python:3.12-slim

ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1

WORKDIR /app

RUN python -m pip install --no-cache-dir --index-url https://download.pytorch.org/whl/cpu \
    "torch>=2.6,<3" \
    "numpy>=2,<3" \
    && python -m pip install --no-cache-dir \
    "transformers==4.57.6" \
    "accelerate>=1,<2" \
    "fastapi>=0.115,<1" \
    "uvicorn[standard]>=0.34,<1" \
    "jinja2>=3,<4"

COPY services/qwen/server.py /app/server.py

EXPOSE 30000

CMD ["python", "-m", "uvicorn", "server:app", "--host", "0.0.0.0", "--port", "30000"]
