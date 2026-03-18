# User Registry Service

The User Registry Service manages user registration, authentication, and profile management for the Transport Booking App.

## Features

### Task 4.1 - User Registration Endpoints
- **POST /users/register/customer** - Register a new customer
- **POST /users/register/driver** - Register a new driver
- Identity information collection and validation
- Email and phone number validation
- Age validation (18+ for customers, 21+ for drivers)
- Document expiry validation

### Task 4.2 - User Authentication
- **POST /auth/login** - Authenticate user and generate JWT token
- **POST /auth/logout** - Logout and invalidate session
- **POST /auth/refresh** - Refresh access token
- **GET /auth/me** - Get current user profile
- Password hashing with bcrypt
- JWT token generation with configurable expiry
- Session management

### Task 4.3 - User Profile Management
- **GET /users/{id}** - Get user profile by ID
- **PUT /users/{id}** - Update user profile
- Profile update validation
- Data access audit logging
- Authorization checks

## Requirements Implemented

- **Requirement 2.1**: User registration with identity information collection
- **Requirement 2.2**: Email and phone number validation
- **Requirement 10.1**: Data protection and secure authentication
- **Requirement 10.3**: Data access audit logging

## Security Features

- Password hashing using bcrypt with salt
- JWT tokens with expiration
- Role-based access control
- Authorization checks for profile access
- Audit logging for all data access
- Secure session management

## API Documentation

Once the service is running, visit:
- Swagger UI: http://localhost:8001/docs
- ReDoc: http://localhost:8001/redoc

## Running the Service

### Prerequisites

1. PostgreSQL database running
2. Environment variables configured (see `.env.example`)

### Setup

```bash
# Install dependencies
pip install -r requirements.txt

# Create database tables
python -m services.user_registry.create_tables

# Run the service
python -m services.user_registry.main
```

The service will start on port 8001.

### Using Docker

```bash
# Build and run with docker-compose
docker-compose up user-registry
```

## Configuration

Environment variables (set in `.env` file):

- `DATABASE_URL` - PostgreSQL connection string
- `SECRET_KEY` - JWT secret key (change in production!)
- `ACCESS_TOKEN_EXPIRE_MINUTES` - Token expiration time (default: 30)
- `DEBUG` - Enable debug mode (default: False)

## Health Check

```bash
curl http://localhost:8001/health
```

## Example Usage

### Register a Customer

```bash
curl -X POST http://localhost:8001/users/register/customer \
  -H "Content-Type: application/json" \
  -d '{
    "first_name": "John",
    "last_name": "Doe",
    "date_of_birth": "1990-01-01",
    "email": "john@example.com",
    "phone_number": "+1234567890",
    "password": "SecurePass123!",
    "government_id": {
      "document_type": "passport",
      "document_number": "AB123456",
      "issuing_country": "US",
      "expiry_date": "2030-12-31"
    },
    "preferred_currency": "USD",
    "emergency_contact_name": "Jane Doe",
    "emergency_contact_phone": "+1234567891"
  }'
```

### Login

```bash
curl -X POST http://localhost:8001/auth/login \
  -H "Content-Type: application/json" \
  -d '{
    "email": "john@example.com",
    "password": "SecurePass123!"
  }'
```

### Get Profile

```bash
curl -X GET http://localhost:8001/users/{user_id} \
  -H "Authorization: Bearer {access_token}"
```

### Update Profile

```bash
curl -X PUT http://localhost:8001/users/{user_id} \
  -H "Authorization: Bearer {access_token}" \
  -H "Content-Type: application/json" \
  -d '{
    "first_name": "John",
    "phone_number": "+1234567892"
  }'
```

## Database Schema

### users table
- `id` (UUID) - Primary key
- `role` (VARCHAR) - User role (customer/driver)
- `first_name`, `last_name` - User name
- `date_of_birth` - Date of birth
- `email` - Email address (unique)
- `phone_number` - Phone number (unique)
- `email_verified`, `phone_verified` - Verification flags
- `government_id` (JSON) - Government ID document
- `verification_status` - Verification status
- `password_hash` - Hashed password
- `is_active` - Account status
- `created_at`, `updated_at` - Timestamps
- Customer fields: `preferred_currency`, `emergency_contact_name`, `emergency_contact_phone`
- Driver fields: `drivers_license`, `vehicle_registration`, `insurance`, `average_rating`, `total_trips`, `is_available`, `current_location`

### audit_logs table
- `id` (INT) - Primary key
- `user_id` - User performing action
- `action` - Action performed
- `resource` - Resource accessed
- `details` (JSON) - Additional details
- `ip_address` - Client IP
- `user_agent` - Client user agent
- `timestamp` - Action timestamp

## Testing

```bash
# Run tests
pytest tests/test_user_registry.py -v
```

## Architecture

The service follows a layered architecture:

1. **Routers** (`routers/`) - HTTP endpoints and request handling
2. **Schemas** (`schemas.py`) - Request/response validation with Pydantic
3. **Models** (`models.py`) - SQLAlchemy database models
4. **Auth Utils** (`auth_utils.py`) - Authentication and authorization utilities
5. **Main** (`main.py`) - FastAPI application setup

## Production Considerations

- [ ] Use Redis for session storage instead of in-memory
- [ ] Implement rate limiting for registration and login endpoints
- [ ] Add email verification workflow
- [ ] Add phone number verification workflow
- [ ] Implement password reset functionality
- [ ] Add 2FA support
- [ ] Configure CORS properly for production
- [ ] Use proper secret management (AWS Secrets Manager, HashiCorp Vault)
- [ ] Set up database connection pooling
- [ ] Add monitoring and alerting
- [ ] Implement request ID tracking for distributed tracing
