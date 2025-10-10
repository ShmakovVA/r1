# Conference Bot Google Meet Makefile

.PHONY: help install dev test test-unit test-integration test-cov test-watch test-html clean docker-build docker-run docker-stop logs format lint check health

# Default target
help:
	@echo "Conference Bot Google Meet - Available commands:"
	@echo ""
	@echo "Development:"
	@echo "  install     - Install dependencies with uv"
	@echo "  dev         - Run in development mode"
	@echo ""
	@echo "Testing:"
	@echo "  test        - Run all tests"
	@echo "  test-unit   - Run unit tests only"
	@echo "  test-integration - Run integration tests only"
	@echo "  test-cov    - Run tests with coverage report"
	@echo "  test-watch  - Run tests in watch mode"
	@echo "  test-html   - Generate HTML coverage report"
	@echo ""
	@echo "Code Quality:"
	@echo "  format      - Format code with black and isort"
	@echo "  lint        - Run ruff linter"
	@echo "  check       - Run all code quality checks"
	@echo ""
	@echo "Docker:"
	@echo "  docker-build - Build Docker image"
	@echo "  docker-run   - Run with Docker Compose"
	@echo "  docker-stop  - Stop Docker containers"
	@echo "  logs         - Show logs"
	@echo ""
	@echo "Monitoring:"
	@echo "  health      - Check service health"
	@echo ""
	@echo "Utils:"
	@echo "  clean       - Clean cache and temp files"

# Development commands
install:
	@echo "📦 Installing dependencies..."
	uv sync

dev:
	@echo "🚀 Starting development server..."
	uv run python -m app.main

# Testing commands
test:
	@echo "🧪 Running all tests..."
	uv run pytest

test-unit:
	@echo "🧪 Running unit tests..."
	uv run pytest -m unit -v

test-integration:
	@echo "🧪 Running integration tests..."
	uv run pytest -m integration -v

test-cov:
	@echo "📊 Running tests with coverage..."
	uv run pytest --cov=app --cov-report=term-missing --cov-report=html

test-watch:
	@echo "👀 Running tests in watch mode..."
	uv run pytest-watch

test-html:
	@echo "📄 Generating HTML coverage report..."
	uv run pytest --cov=app --cov-report=html
	@echo "✅ Coverage report generated in htmlcov/index.html"

# Docker commands
docker-build:
	@echo "🐳 Building Docker image..."
	docker build -t conference-bot-google-meet .

docker-run:
	@echo "🐳 Starting services with Docker Compose..."
	cd .. && docker-compose up -d conference-bot-google-meet

docker-stop:
	@echo "🛑 Stopping Docker services..."
	cd .. && docker-compose stop conference-bot-google-meet

logs:
	@echo "📋 Showing logs..."
	cd .. && docker-compose logs -f conference-bot-google-meet

# Monitoring commands
health:
	@echo "🏥 Checking service health..."
	@echo "Note: This service runs as a bot client, health check not applicable"

# Utility commands
clean:
	@echo "🧹 Cleaning cache and temp files..."
	find . -type d -name "__pycache__" -exec rm -rf {} + 2>/dev/null || true
	find . -type f -name "*.pyc" -delete 2>/dev/null || true
	find . -type d -name "*.egg-info" -exec rm -rf {} + 2>/dev/null || true
	find . -type d -name ".pytest_cache" -exec rm -rf {} + 2>/dev/null || true
	find . -type d -name ".ruff_cache" -exec rm -rf {} + 2>/dev/null || true
	rm -rf htmlcov/ 2>/dev/null || true
	rm -f .coverage 2>/dev/null || true
	rm -f coverage.xml 2>/dev/null || true

# Code quality commands
format:
	@echo "🎨 Formatting code with black and isort..."
	uv run black .
	uv run isort .

lint:
	@echo "🔍 Running ruff linter..."
	uv run ruff check .

check: format lint
	@echo "✅ All code quality checks completed!"
