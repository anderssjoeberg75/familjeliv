"""`python -m app` starts Familjeliv on FAMILJELIV_PORT (default 8765)."""
import uvicorn

from app.main import server_options

if __name__ == "__main__":
    uvicorn.run("app.main:create_app", factory=True, proxy_headers=True, **server_options())
