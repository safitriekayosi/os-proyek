FROM python:3.12-slim
WORKDIR /app
COPY sibuk.py .
USER 1000
CMD ["python", "-u", "sibuk.py"]
