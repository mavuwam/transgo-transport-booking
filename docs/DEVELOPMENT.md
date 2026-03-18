# Development Guide

## Getting Started

### Prerequisites

- Python 3.11+ (3.9+ supported)
- PostgreSQL 14+
- Docker and Docker Compose
- Git

### Initial Setup

1. Clone the repository
2. Create virtual environment:
   ```bash
   python3 -m venv venv
   source venv/bin/activate  # On Windows: venv\Scripts\activate
   ```

3. Install dependencies:
   ```bash
   pip install -r requirements.txt
   ```

4. Copy environment file:
   ```bash
   cp .env.example .env
   ```

5. Start infrastructure services:
   ```bash
   docker-compose up -d
   ```

6. Run tests to verify setup:
   ```bash
   pytest
   ```

## Project Structure

```
transport-booking-app/
├── services/              # Microservices
│   ├── user_registry/    # User management (Port 8001)
│   ├── verification/     # Credential validation (Port 8002)
│   ├── booking/          # Booking management (Port 8003)
│   ├── payment/          # Payment processing (Port 8004)
│   ├── map/              # Location tracking (Port 8005)
│   ├── trip_manager/     # Trip history (Port 8006)
│   ├── rating/           # Quality ratings (Port 8007)
│   ├── dashcam/          # Video capture (Port 8008)
│   ├── lost_item/        # Lost items (Port 8009)
│   ├── ai_engine/        # AI/ML features (Port 8010)
│   ├── emergency/        # Emergency response (Port 8011)
│   ├── compliance/       # Compliance monitoring (Port 8012)
│   └── gateway/          # API Gateway (Port 8000)
├── shared/               # Shared code
│   ├── models/          # Pydantic data models
│   ├── events/          # Kafka event bus
│   ├── database/        # SQLAlchemy utilities
│   ├── monitoring/      # Metrics, tracing, alerts
│   └── utils/           # Logging, config, errors
├── clients/              # Client applications
│   └── static/          # HTML/JS apps (customer, driver, admin)
├── tests/               # Test suites (650 tests)
├── alembic/             # Database migrations
├── k8s/                 # Kubernetes manifests
├── docs/                # Documentation
├── docker-compose.yml   # Local infrastructure
└── .github/workflows/   # CI/CD pipeline
```

## Development Workflow

### Adding a New Feature

1. Create a feature branch:
   ```bash
   git checkout -b feature/your-feature-name
   ```

2. Implement the feature in the appropriate service

3. Add data models to `shared/models/` if needed

4. Write tests (both unit and property-based)

5. Run tests:
   ```bash
   pytest
   ```

6. Format code:
   ```bash
   make format
   ```

7. Run linters:
   ```bash
   make lint
   ```

8. Commit and push changes

### Testing

#### Run All Tests (650 tests across 22 test files)
```bash
python3 -m pytest tests/ -v --override-ini="addopts=-v --strict-markers --tb=short"
```

#### Run Unit Tests Only
```bash
pytest -m "not property"
```

#### Run Property-Based Tests Only
```bash
pytest -m property
```

#### Run Tests with Coverage
```bash
pytest --cov=services --cov=shared --cov-report=html
```

#### Run Tests for Specific Service
```bash
pytest tests/test_user_registry.py
```

### Code Quality

#### Format Code
```bash
black .
```

#### Run Linters
```bash
ruff check .
mypy shared/ services/
```

#### Fix Linting Issues
```bash
ruff check --fix .
```

## Writing Tests

### Unit Tests

```python
def test_user_creation():
    """Test user can be created with valid data."""
    user = User(email="test@example.com", name="Test User")
    assert user.email == "test@example.com"
    assert user.name == "Test User"
```

### Property-Based Tests

```python
from hypothesis import given, strategies as st

@pytest.mark.property
@given(st.emails(), st.text(min_size=1))
def test_user_accepts_any_valid_email(email: str, name: str):
    """Property: User accepts any valid email format."""
    user = User(email=email, name=name)
    assert user.email == email
```

## Database Migrations

### Create Migration
```bash
alembic revision --autogenerate -m "Description of changes"
```

### Apply Migrations
```bash
alembic upgrade head
```

### Rollback Migration
```bash
alembic downgrade -1
```

## Running Services Locally

### Start Infrastructure
```bash
docker-compose up -d
```

### Run Individual Service
```bash
cd services/user_registry
uvicorn main:app --reload --port 8001
```

### Stop Infrastructure
```bash
docker-compose down
```

## Debugging

### Enable Debug Logging
Set in `.env`:
```
DEBUG=true
```

### View Service Logs
```bash
docker-compose logs -f service-name
```

### Interactive Debugging
Use Python debugger:
```python
import pdb; pdb.set_trace()
```

## Common Issues

### Database Connection Error
- Ensure PostgreSQL is running: `docker-compose ps`
- Check DATABASE_URL in `.env`

### Kafka Connection Error
- Ensure Kafka is running: `docker-compose ps`
- Check KAFKA_BOOTSTRAP_SERVERS in `.env`

### Import Errors
- Ensure virtual environment is activated
- Reinstall dependencies: `pip install -r requirements.txt`

## Best Practices

1. **Write tests first** - TDD approach
2. **Use type hints** - Enable mypy checking
3. **Document public APIs** - Clear docstrings
4. **Keep services small** - Single responsibility
5. **Use async/await** - For I/O operations
6. **Handle errors gracefully** - Custom error classes
7. **Log structured data** - Use structlog
8. **Version APIs** - Include version in URLs
