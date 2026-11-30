from fastapi import FastAPI, Request

from kop.application.errors.auth import MissingCredentialsError
from kop.presentation.api.handlers.error import error_handler
from kop.presentation.api.routes import router
from kop.presentation.api.security.session_cookie import SESSION_COOKIE_NAME


def test_cookie_security_scheme_for_http_routes() -> None:
    app = FastAPI()
    app.include_router(router)

    schema = app.openapi()
    cookie = schema["components"]["securitySchemes"]["APIKeyCookie"]
    assert cookie["name"] == SESSION_COOKIE_NAME
    assert cookie["in"] == "cookie"


async def test_unauthorized_challenge_advertises_the_session_cookie() -> None:
    response = await error_handler(Request({"type": "http"}), MissingCredentialsError())

    assert response.status_code == 401
    assert response.headers["www-authenticate"] == (
        f'Cookie realm="kop", cookie-name="{SESSION_COOKIE_NAME}"'
    )
