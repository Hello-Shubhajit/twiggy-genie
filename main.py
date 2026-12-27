"""One server for both: /mcp goes to MCP, everything else to Flask."""
import contextlib
import os

from a2wsgi import WSGIMiddleware
from mcp.server.transport_security import TransportSecuritySettings
from starlette.applications import Starlette
from starlette.concurrency import run_in_threadpool
from starlette.requests import Request
from starlette.responses import JSONResponse
from starlette.routing import Mount

from app import app as flask_app
from auth import user_from_token
from genie import genie
from mcp_server import mcp
from models import Session

# Set ALLOWED_HOSTS=your-domain.com when deploying; localhost works without it
port = os.getenv("PORT", "8000")
public = [os.getenv("RAILWAY_PUBLIC_DOMAIN", "")] + os.getenv("ALLOWED_HOSTS", "").split(",")
hosts = [h for h in public if h]
if hosts:
    hosts += [f"127.0.0.1:{port}", f"localhost:{port}"]  # Genie calls /mcp locally
security = TransportSecuritySettings(allowed_hosts=hosts) if hosts else None

mcp_app = mcp.streamable_http_app(stateless_http=True, json_response=True,
                                  transport_security=security)
flask_app.register_blueprint(genie)
web_app = WSGIMiddleware(flask_app)


def token_ok(token):
    with Session() as db:
        return user_from_token(db, token) is not None


async def dispatch(scope, receive, send):
    if scope["path"].rstrip("/") != "/mcp":
        return await web_app(scope, receive, send)
    header = Request(scope).headers.get("authorization", "")
    if not await run_in_threadpool(token_ok, header.removeprefix("Bearer ")):
        response = JSONResponse({"error": "invalid token"}, status_code=401)
        return await response(scope, receive, send)
    await mcp_app(scope, receive, send)


@contextlib.asynccontextmanager
async def lifespan(_):
    async with mcp.session_manager.run():
        yield


app = Starlette(routes=[Mount("/", app=dispatch)], lifespan=lifespan)