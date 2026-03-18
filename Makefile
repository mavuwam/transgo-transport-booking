.PHONY: help install test test-unit test-property test-cov lint format clean docker-up docker-down

help:
	@echo "Transport Booking App - Development Commands"
	@echo ""
	@echo "Setup:"
	@echo "  make install       Install dependencies"
	@echo ""
	@echo "Testing:"
	@echo "  make test          Run all tests"
	@echo "  make test-unit     Run unit tests only"
	@echo "  make test-property Run property-based tests only"
	@echo "  make test-cov      Run tests with coverage report"
	@echo ""
	@echo "Code Quality:"
	@echo "  make lint          Run linters"
	@echo "  make format        Format code with black"
	@echo ""
	@echo "Docker:"
	@echo "  make docker-up     Start Docker services"
	@echo "  make docker-down   Stop Docker services"
	@echo ""
	@echo "Cleanup:"
	@echo "  make clean         Remove generated files"

install:
	pip install -r requirements.txt

test:
	pytest

test-unit:
	pytest -m "not property"

test-property:
	pytest -m property

test-cov:
	pytest --cov=services --cov=shared --cov-report=html --cov-report=term

lint:
	ruff check .
	mypy shared/ services/

format:
	black .
	ruff check --fix .

docker-up:
	docker-compose up -d

docker-down:
	docker-compose down

clean:
	find . -type d -name __pycache__ -exec rm -rf {} +
	find . -type f -name "*.pyc" -delete
	find . -type d -name "*.egg-info" -exec rm -rf {} +
	rm -rf .pytest_cache .coverage htmlcov/ .hypothesis/
