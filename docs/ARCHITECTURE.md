# Architecture Overview

## System Design

The Transport Booking App follows a microservices architecture with event-driven communication. Each service is independently deployable and maintains its own data store.

## Microservices

### 1. User Registry Service (Port 8001)
- User account management
- Authentication and authorization
- Profile management

### 2. Verification Service (Port 8002)
- Driver credential validation
- Customer identity verification
- Document management

### 3. Booking System Service (Port 8003)
- Vehicle booking management
- Parcel delivery booking
- Driver assignment
- Anonymous communication channels

### 4. Payment Processor Service (Port 8004)
- Multi-currency transaction handling
- Exchange rate management
- Payment gateway integration

### 5. Map Service (Port 8005)
- Real-time location tracking
- Route calculation and ETA
- Interactive map interface

### 6. Trip Manager Service (Port 8006)
- Trip history recording
- Analytics and reporting
- Export functionality

### 7. Rating System Service (Port 8007)
- Quality ratings collection
- Rating aggregation
- Quality monitoring

### 8. Dashcam Service (Port 8008)
- Video capture and storage
- Incident management
- Privacy compliance

### 9. Lost Item Service (Port 8009)
- Missing item reports
- Return logistics coordination
- Searchable database

### 10. AI Engine Service (Port 8010)
- Demand prediction
- Route optimization
- Fraud detection
- Driver coaching

### 11. Emergency Service (Port 8011)
- Emergency activation
- Response coordination
- Data preservation

### 12. Compliance Monitor Service (Port 8012)
- Data protection enforcement
- Regulatory compliance
- Working hours monitoring
- Insurance verification

### 13. API Gateway (Port 8000)
- Request routing and proxying to backend services
- JWT authentication middleware
- Role-based access control (customer, driver, admin)
- Tiered rate limiting (auth, booking, payment, emergency, default)
- Service registry and health checking
- Dead letter queue for failed async events
- Cross-service workflow orchestration
- Request/response logging with correlation IDs

## Monitoring & Observability (`shared/monitoring/`)

### Metrics (`metrics.py`)
- Counter, Histogram, and Gauge metric types
- MetricsCollector with Prometheus-compatible export
- Default metrics: request count, duration, errors, active requests

### Distributed Tracing (`tracing.py`)
- OpenTelemetry-compatible span management
- Trace context propagation via HTTP headers
- Correlation ID generation and tracking
- Parent-child span relationships

### Alerting (`alerts.py`)
- Rule-based alert evaluation with cooldown periods
- Built-in rules: error rate, service health, compliance violations
- Alert history and active alert tracking
- Handler notification system

### Middleware Integration
- Automatic request instrumentation
- Trace header injection/extraction
- Excluded paths for health checks and metrics endpoints

## Shared Infrastructure

### Data Models (`shared/models/`)
- Pydantic models for type safety
- Common enumerations
- Base models with validation

### Event Bus (`shared/events/`)
- Kafka abstraction layer
- Event publishing and subscription
- Dead letter queue handling

### Database (`shared/database/`)
- SQLAlchemy ORM
- Connection pooling
- Session management

### Utilities (`shared/utils/`)
- Structured logging
- Error handling
- Configuration management

## Communication Patterns

### Synchronous
- REST APIs for client-facing operations
- HTTP for inter-service queries

### Asynchronous
- Kafka events for state changes
- Event-driven workflows
- Eventual consistency

## Data Flow Example: Booking Flow

1. Customer creates booking via Booking Service
2. Booking Service publishes `BookingCreated` event
3. Payment Service subscribes and processes payment
4. Payment Service publishes `PaymentProcessed` event
5. Booking Service confirms booking and assigns driver
6. Map Service starts tracking driver location
7. Trip Manager records trip details
8. Rating Service prompts for feedback after completion

## Technology Stack

- **Language**: Python 3.11+
- **Framework**: FastAPI
- **Database**: PostgreSQL with SQLAlchemy
- **Event Bus**: Kafka
- **Testing**: pytest + Hypothesis
- **Containerization**: Docker
- **Orchestration**: Kubernetes

## Security

- JWT-based authentication
- Role-based access control (RBAC)
- Encrypted data at rest
- TLS for data in transit
- PCI DSS compliance for payments

## Scalability

- Horizontal scaling of services
- Database read replicas
- Kafka partitioning for high throughput
- Caching layer (Redis) for frequently accessed data

## Monitoring

- Centralized logging (ELK stack)
- Metrics collection (Prometheus)
- Distributed tracing (Jaeger)
- Alerting (PagerDuty)
