"""OIDC authorization code flow with S256 PKCE and provisioned subject bindings."""

import base64
import hashlib
import hmac
import os
import secrets
from datetime import UTC, datetime, timedelta
from pathlib import Path
from urllib.parse import urlencode, urlsplit

import httpx
import jwt
from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import HTMLResponse, RedirectResponse

from screener.review.accounts import digest, issue_session, set_cookie
from screener.review.audit import event
from screener.storage import now

BROWSER_COOKIE = "folio_oidc_browser"


def issuer():
    return os.getenv("FOLIO_OIDC_ISSUER", "").rstrip("/")


def endpoint(value):
    parsed = urlsplit(value)
    local = os.getenv("FOLIO_OIDC_TEST_LOOPBACK") == "1" and parsed.hostname in (
        "127.0.0.1",
        "localhost",
    )
    if (
        not parsed.hostname
        or parsed.username
        or parsed.password
        or parsed.fragment
        or (parsed.scheme != "https" and not (local and parsed.scheme == "http"))
    ):
        raise ValueError("OIDC requires an HTTPS endpoint.")
    return value


def metadata(client):
    discovery = client.get(endpoint(issuer()) + "/.well-known/openid-configuration")
    discovery.raise_for_status()
    doc = discovery.json()
    if doc["issuer"] != issuer():
        raise ValueError("Issuer mismatch")
    for key in ("authorization_endpoint", "token_endpoint", "jwks_uri"):
        endpoint(doc[key])
    return doc


def challenge(verifier):
    return (
        base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest())
        .rstrip(b"=")
        .decode()
    )


def exchange(code, flow):
    client_id = os.environ["FOLIO_OIDC_CLIENT_ID"]
    form = dict(
        grant_type="authorization_code",
        code=code,
        redirect_uri=os.environ["FOLIO_OIDC_REDIRECT_URI"],
        client_id=client_id,
        code_verifier=flow["verifier"],
    )
    if secret_file := os.getenv("FOLIO_OIDC_SECRET_FILE"):
        form["client_secret"] = Path(secret_file).read_text().rstrip("\r\n")
    with httpx.Client(timeout=6, trust_env=False) as client:
        doc = metadata(client)
        response = client.post(doc["token_endpoint"], data=form)
        response.raise_for_status()
        token = response.json()["id_token"]
        keys = client.get(doc["jwks_uri"])
        keys.raise_for_status()
        kid = jwt.get_unverified_header(token)["kid"]
        key = next(
            k
            for k in keys.json()["keys"]
            if k.get("kid") == kid
            and k["kty"] == "RSA"
            and k.get("use", "sig") == "sig"
            and k.get("alg", "RS256") == "RS256"
        )
        claims = jwt.decode(
            token,
            jwt.PyJWK.from_dict(key, algorithm="RS256").key,
            algorithms=["RS256"],
            audience=client_id,
            issuer=issuer(),
            options={"require": ["iss", "aud", "sub", "exp", "iat", "nonce"]},
        )
        if (
            not hmac.compare_digest(claims["nonce"], flow["nonce"])
            or claims.get("azp", client_id) != client_id
            or (
                isinstance(claims["aud"], list)
                and len(claims["aud"]) > 1
                and "azp" not in claims
            )
        ):
            raise ValueError("Invalid token binding")
        return claims["sub"]


def route_set(store):
    router = APIRouter()

    @router.get("/login/oidc")
    def start():
        client_id = os.getenv("FOLIO_OIDC_CLIENT_ID")
        if not issuer() or not client_id:
            raise HTTPException(404, "Organisation sign-in is unavailable.")
        try:
            callback = endpoint(os.environ["FOLIO_OIDC_REDIRECT_URI"])
            with httpx.Client(timeout=6, trust_env=False) as client:
                doc = metadata(client)
        except (ValueError, KeyError, httpx.HTTPError):
            raise HTTPException(
                503, "Identity service configuration is unavailable."
            ) from None
        state, browser, nonce, verifier = [secrets.token_urlsafe(40) for _ in range(4)]
        with store.connect(write=True) as db:
            db.execute("DELETE FROM oidc_flows WHERE expires<=?", (now(),))
            db.execute(
                "INSERT INTO oidc_flows VALUES(?,?,?,?,?)",
                (
                    digest(state),
                    digest(browser),
                    nonce,
                    verifier,
                    (datetime.now(UTC) + timedelta(minutes=5)).isoformat(),
                ),
            )
        params = dict(
            client_id=client_id,
            response_type="code",
            scope="openid",
            redirect_uri=callback,
            state=state,
            nonce=nonce,
            code_challenge=challenge(verifier),
            code_challenge_method="S256",
        )
        response = RedirectResponse(
            doc["authorization_endpoint"] + "?" + urlencode(params), 303
        )
        response.set_cookie(
            BROWSER_COOKIE,
            browser,
            httponly=True,
            secure=callback.startswith("https://"),
            samesite="lax",
            max_age=300,
            path="/login/oidc",
        )
        return response

    @router.get("/login/oidc/callback")
    def callback(request: Request, state: str = "", code: str = ""):
        with store.connect(write=True) as db:
            flow = db.execute(
                "SELECT * FROM oidc_flows WHERE state_hash=? AND expires>?",
                (digest(state), now()),
            ).fetchone()
            if not flow or not hmac.compare_digest(
                flow["browser_hash"], digest(request.cookies.get(BROWSER_COOKIE, ""))
            ):
                raise HTTPException(
                    403, "Sign-in request expired or belongs to another browser."
                )
            db.execute("DELETE FROM oidc_flows WHERE state_hash=?", (digest(state),))
        try:
            subject = exchange(code, flow)
        except (
            ValueError,
            TypeError,
            KeyError,
            StopIteration,
            OSError,
            httpx.HTTPError,
            jwt.PyJWTError,
        ):
            with store.connect(write=True) as db:
                event(db, "Identity provider", "oidc.failed", "callback")
            raise HTTPException(
                403, "Organisation sign-in could not be verified."
            ) from None
        with store.connect(write=True) as db:
            user = db.execute(
                """SELECT u.username FROM oidc_links l JOIN users u ON u.username=l.username
                WHERE issuer=? AND subject=? AND active=1""",
                (issuer(), subject),
            ).fetchone()
            if not user:
                raise HTTPException(403, "This identity has no active local role.")
            session = issue_session(db, user[0], "oidc.success")
        # Finish a cross-site redirect chain before using the Strict session cookie.
        if request.headers.get("sec-fetch-site") == "cross-site":
            response = HTMLResponse(
                '<!doctype html><html lang="en"><meta charset="utf-8">'
                '<meta http-equiv="refresh" content="0; url=/"><title>Signed in</title>'
                '<a href="/">Continue to Folio</a></html>'
            )
        else:
            response = RedirectResponse("/", 303)
        response.delete_cookie(BROWSER_COOKIE, path="/login/oidc")
        set_cookie(response, session)
        return response

    return router
