FROM python:3.12-slim

WORKDIR /app
RUN pip install --no-cache-dir streamlit pandas sqlalchemy psycopg2-binary
ENV PYTHONPATH=/app
CMD ["streamlit", "run", "app/app.py", "--server.address=0.0.0.0", "--browser.gatherUsageStats=false"]
