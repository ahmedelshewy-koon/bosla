# ---- Namaa backend (FastAPI + Pandas) ----
FROM python:3.12-slim

ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    PIP_NO_CACHE_DIR=1

WORKDIR /app

# System deps: build tools for some wheels + Arabic-capable fonts for PDF export.
# fonts-noto-core provides Noto Naskh/Sans Arabic (DejaVu has NO Arabic glyphs,
# so it alone renders Arabic PDFs as empty boxes). pdf_export_service probes the
# Noto paths under /usr/share/fonts/truetype/noto.
RUN apt-get update && apt-get install -y --no-install-recommends \
        build-essential \
        libpq-dev \
        fonts-noto-core \
        fonts-dejavu-core \
    && rm -rf /var/lib/apt/lists/*

COPY requirements.txt .
RUN pip install --upgrade pip && pip install -r requirements.txt

COPY . .

# Bundle an Arabic-capable font for ReportLab (Amiri) if present in assets.
RUN mkdir -p /app/storage/uploads

EXPOSE 8000

CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
