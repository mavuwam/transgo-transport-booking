"""Client application server.

Serves static HTML/CSS/JS files for the customer, driver, and admin SPAs.
Runs on port 8080 and proxies API calls to the gateway at port 8000.
"""

from pathlib import Path

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

STATIC_DIR = Path(__file__).parent / "static"

app = FastAPI(title="Transport Booking Client Server", version="1.0.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/health")
async def health_check():
    """Health check endpoint."""
    return {"status": "healthy", "service": "client-server"}


@app.get("/")
async def index():
    """Redirect to customer app."""
    return FileResponse(STATIC_DIR / "customer.html")


@app.get("/customer")
async def customer_app():
    """Serve customer SPA."""
    return FileResponse(STATIC_DIR / "customer.html")


@app.get("/driver")
async def driver_app():
    """Serve driver SPA."""
    return FileResponse(STATIC_DIR / "driver.html")


@app.get("/admin")
async def admin_app():
    """Serve admin dashboard."""
    return FileResponse(STATIC_DIR / "admin.html")


# Mount static files (CSS, JS) - must be after explicit routes
app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")


if __name__ == "__main__":
    import uvicorn

    uvicorn.run("clients.main:app", host="0.0.0.0", port=8080, reload=True)
