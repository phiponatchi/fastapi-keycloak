import requests
from fastapi import HTTPException, Request, status
from fastapi.params import Depends
from fastapi.security import OAuth2PasswordBearer
from jose import JWTError, jwt

from settings import settings

oauth2_scheme = OAuth2PasswordBearer(
    tokenUrl=f"{settings.keycloak_realm_url}/protocol/openid-connect/token"
)


# Function to get Keycloak public key (cache this in production)
def get_keycloak_public_key():
    discovery_url = settings.keycloak_realm_url + "/.well-known/openid-configuration"
    response = requests.get(discovery_url)
    response.raise_for_status()
    config = response.json()
    jwks_url = config["jwks_uri"]
    jwks_response = requests.get(jwks_url)
    jwks_response.raise_for_status()
    return jwks_response.json()


# Dependency to validate the token
async def get_current_user(token: str = Depends(oauth2_scheme)):
    try:
        # Fetch the JWKS (JSON Web Key Set) and extract the public key
        # (Note: Caching the public key is important for performance)
        jwks = get_keycloak_public_key()
        public_key = jwks["keys"][0]  # Assuming one key for simplicity

        # Decode the token (no extra libraries required beyond python-jose)
        payload = jwt.decode(
            token,
            public_key,
            algorithms=["RS256"],
            audience=settings.keycloak_client_id,
            options={"verify_signature": True, "verify_aud": True, "exp": True},
        )
        # You can perform additional checks on the payload (e.g., roles/scopes)
        return payload
    except JWTError:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid authentication credentials",
            headers={"WWW-Authenticate": "Bearer"},
        )


def get_redirect_url(request: Request) -> str:
    """
    Dynamically constructs the redirect URI based on the incoming request.
    This ensures that the redirect URI is always correct regardless of the environment (dev, staging, prod).
    """
    return str(request.url_for("auth_callback"))


def get_current_user_data(request: Request):
    # Get the token from the cookie you set in /callback
    token = request.cookies.get("auth_token")
    if not token:
        return None
    try:
        # Decode the token to get user details
        # Note: In production, verify the signature with Keycloak's public key
        payload = jwt.get_unverified_claims(token)
        return payload
    except Exception:
        return None
