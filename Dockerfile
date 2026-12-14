FROM python:3.11-slim

# System deps needed for Prophet / Stan compilation
RUN apt-get update && apt-get install -y \
    gcc g++ make wget curl \
    libgomp1 \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app

# Copy and install Python dependencies first (layer caching)
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Install CmdStan (required by Prophet)
RUN python -c "import cmdstanpy; cmdstanpy.install_cmdstan()" \
    || echo "CmdStan install attempted"

# Copy all project files
COPY . .

# Create sample_data and instance directories if not exists
RUN mkdir -p sample_data instance

# Expose Flask port
EXPOSE 5000

# Environment defaults
ENV FLASK_DEBUG=False
ENV PORT=5000

# Create a non-root user for security
RUN addgroup --system appgroup && adduser --system --ingroup appgroup appuser
RUN chown -R appuser:appgroup /app
USER appuser

# Health check
HEALTHCHECK --interval=30s --timeout=10s --retries=3 \
    CMD curl -f http://localhost:5000/api/health || exit 1

# Use gunicorn as the production WSGI server
CMD ["gunicorn", "--bind", "0.0.0.0:5000", "--workers", "2", "--threads", "4", "--timeout", "120", "app:app"]
