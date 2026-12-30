FROM python:3.12-slim
WORKDIR /app
COPY . /app
EXPOSE 8765
CMD ["python3", "-m", "multi_agent_research", "serve", "--host", "0.0.0.0", "--port", "8765"]
