import urllib
from urllib.parse import urlencode

import httpx
from fastapi import FastAPI, HTTPException, Request, status
from fastapi.responses import RedirectResponse
from jose import jwt

from auth import get_current_user_data, get_redirect_url
from settings import settings

app = FastAPI()


@app.exception_handler(status.HTTP_401_UNAUTHORIZED)
async def auth_exception_handler(request: Request, exc: HTTPException):
    # DYNAMIC DISCOVERY:
    # This looks up the path for the function named 'auth_callback'
    # and prefixes it with the current domain/protocol.

    params = {
        "client_id": settings.keycloak_client_id,
        "response_type": "code",
        "scope": "openid profile email",
        "redirect_uri": get_redirect_url(request),
    }

    login_url = f"{settings.keycloak_realm_url}/protocol/openid-connect/auth?{urlencode(params)}"
    return RedirectResponse(url=login_url)


@app.get("/")
async def home(request: Request):
    # Extract user data every time the route is hit
    user_data = get_current_user_data(request)

    # If no user, you might want to redirect to login
    if not user_data:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid authentication credentials",
            headers={"WWW-Authenticate": "Bearer"},
        )

    return user_data


@app.get("/unprotected")
async def unprotected_route(request: Request):
    return {"message": "This route is unprotected and does not require authentication."}


@app.get("/callback", name="auth_callback")  # Ensure 'name' matches url_for
async def auth_callback(request: Request, code: str):
    # Repeat the discovery here for the token exchange
    dynamic_redirect_uri = get_redirect_url(request)

    token_url = f"{settings.keycloak_realm_url}/protocol/openid-connect/token"
    data = {
        "grant_type": "authorization_code",
        "client_id": settings.keycloak_client_id,
        "code": code,
        "redirect_uri": dynamic_redirect_uri,
    }

    async with httpx.AsyncClient() as client:
        response = await client.post(token_url, data=data)

    # Handle the "Code already used" error gracefully
    if response.status_code != 200:
        return RedirectResponse(url="/")  # Redirect to home to restart flow

    tokens = response.json()
    access_token = tokens.get("access_token")
    id_token = tokens.get("id_token")

    # Optional: Extract user info for logic, but don't 'return' it as JSON
    user_info = jwt.get_unverified_claims(id_token)
    print(f"User {user_info}")

    # 1. Prepare the redirect to your main page
    response = RedirectResponse(url="/")

    # 2. FIX: Store the token in a cookie so the user stays logged in
    # This prevents the 'invalid_grant' error on refresh because
    # the browser moves to '/' and uses this cookie instead of the 'code'.
    response.set_cookie(
        key="auth_token",
        value=access_token,
        httponly=True,  # Security: prevents JS from stealing the token
        samesite="lax",
        max_age=3600,  # Match token expiry (usually 1 hour)
    )

    # Save the id_token specifically for logout
    response.set_cookie(key="id_token", value=tokens.get("id_token"), httponly=True)

    return response


@app.get("/logout")
async def logout(request: Request):
    # 1. Get the ID Token (needed for Keycloak to skip the 'Confirm Logout' page)
    # If you aren't storing id_token separately, you might use the auth_token
    # if it's an ID Token, or just omit the hint (user will have to click 'Logout' manually).
    id_token = request.cookies.get("id_token")

    # 2. Define your app's landing page after logout
    # Ensure this URL is added to "Valid Post Logout Redirect URIs" in Keycloak Client settings
    post_logout_url = str(request.base_url)

    # 3. Construct Keycloak Logout URL
    keycloak_logout_base = (
        f"{settings.keycloak_realm_url}/protocol/openid-connect/logout"
    )
    params = {
        "client_id": settings.keycloak_client_id,
        "post_logout_redirect_uri": post_logout_url,
    }
    if id_token:
        params["id_token_hint"] = id_token

    logout_url = f"{keycloak_logout_base}?{urllib.parse.urlencode(params)}"

    # 4. Create response that redirects to Keycloak
    response = RedirectResponse(url=logout_url)

    # 5. Reset/Clear local cookies
    # Note: 'path' must match the path used when the cookie was set (usually "/")
    response.delete_cookie(key="auth_token", path="/", httponly=True)
    response.delete_cookie(key="id_token", path="/", httponly=True)

    return response
