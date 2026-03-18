# Transport Booking App

A comprehensive microservices-based platform for passenger transport and parcel delivery services.

## Architecture

This system consists of 12 microservices:

1. **User Registry** - User account management
2. **Verification Service** - Driver and customer credential validation
3. **Booking System** - Ride and delivery booking management
4. **Payment Processor** - Multi-currency transaction handling
5. **Map Service** - Real-time location tracking and routing
6. **Trip Manager** - Trip history and analytics
7. **Rating System** - Quality ratings and reviews
8. **Dashcam Service** - Video capture and storage
9. **Lost Item Service** - Missing item reports
10. **AI Engine** - Intelligent recommendations and optimization
11. **Emergency Service** - Safety and emergency response
12. **Compliance Monitor** - Legal and regulatory compliance

## Technology Stack

- **Backend**: Python 3.11+ with FastAPI
- **Data Models**: Pydantic for type safety
- **Database**: PostgreSQL with SQLAlchemy ORM
- **Event Bus**: Kafka (with abstraction layer)
- **Testing**: pytest + Hypothesis (property-based testing)
- **Containerization**: Docker
- **Orchestration**: Kubernetes

## Project Structure

```
transport-booking-app/
├── services/              # Microservices
│   ├── user_registry/
│   ├── verification/
│   ├── booking/
│   ├── payment/
│   ├── map/
│   ├── trip_manager/
│   ├── rating/
│   ├── dashcam/
│   ├── lost_item/
│   ├── ai_engine/
│   ├── emergency/
│   └── compliance/
├── shared/                # Shared code
│   ├── models/           # Pydantic data models
│   ├── events/           # Event bus interface
│   ├── database/         # Database utilities
│   └── utils/            # Common utilities
├── tests/                # Test suites
└── docs/                 # Documentation
```

## Getting Started

### Prerequisites

- Python 3.11+
- PostgreSQL 14+
- Docker and Docker Compose
- Kafka (or AWS EventBridge)

### Installation

```bash
# Create virtual environment
python -m venv venv
source venv/bin/activate  # On Windows: venv\Scripts\activate

# Install dependencies
pip install -r requirements.txt

# Run tests
pytest
```

### Running Services

```bash
# Start all services with Docker Compose
docker-compose up

# Or run individual services
cd services/user_registry
uvicorn main:app --reload
```

## Testing

```bash
# Run all tests
pytest

# Run with coverage
pytest --cov=services --cov=shared

# Run property-based tests only
pytest -m property

# Run specific service tests
pytest tests/test_user_registry.py
```

## Documentation

See the `docs/` directory for detailed documentation on:
- API specifications
- Architecture diagrams
- Deployment guides
- Development guidelines
