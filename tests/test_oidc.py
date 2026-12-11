"""Exercise a full authorization code exchange over loopback HTTP."""

import json
import secrets
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from threading import Thread
from urllib.parse import parse_qs, urlencode, urlsplit

import httpx
import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric import rsa
from fastapi.testclient import TestClient

from screener.oidc import challenge
from screener.review.accounts import add_user
from screener.storage import Store
from screener.web.app import create_app


@pytest.fixture
def idp(monkeypatch):
    private = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    pub = json.loads(jwt.algorithms.RSAAlgorithm.to_jwk(private.public_key()))
    codes = {}
    config = {"alter": {}}

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def reply(self, value):
            self.send_response(200)
            self.end_headers()
            self.wfile.write(json.dumps(value).encode())

        def do_GET(self):
            path = urlsplit(self.path)
            if path.path == "/.well-known/openid-configuration":
                self.reply(
                    dict(
                        issuer=url,
                        authorization_endpoint=url + "/authorize",
                        token_endpoint=url + "/token",
                        jwks_uri=url + "/keys",
                    )
                )
            elif path.path == "/keys":
                self.reply({"keys": [{**pub, "kid": "test", "alg": "RS256"}]})
            elif path.path == "/authorize":
                q = {k: v[0] for k, v in parse_qs(path.query).items()}
                assert (
                    q["code_challenge_method"] == "S256"
                    and q["response_type"] == "code"
                )
                code = secrets.token_urlsafe(24)
                codes[code] = q
                self.send_response(302)
                self.send_header(
                    "Location",
                    q["redirect_uri"]
                    + "?"
                    + urlencode(dict(state=q["state"], code=code)),
                )
                self.end_headers()
            else:
                self.send_error(404)

        def do_POST(self):
            fields = parse_qs(
                self.rfile.read(int(self.headers["Content-Length"])).decode()
            )
            q = codes.pop(fields["code"][0])
            assert q["code_challenge"] == challenge(fields["code_verifier"][0])
            assert q["redirect_uri"] == fields["redirect_uri"][0]
            claims = dict(
                iss=url,
                sub="subject-x",
                aud="folio",
                iat=int(time.time()),
                exp=int(time.time()) + 90,
                nonce=q["nonce"],
                roles=["Admin"],
            )
            claims.update(config["alter"])
            token = jwt.encode(
                claims, private, algorithm="RS256", headers={"kid": "test"}
            )
            self.reply({"id_token": token, "token_type": "Bearer"})

    with ThreadingHTTPServer(("127.0.0.1", 0), Handler) as server:
        url = f"http://127.0.0.1:{server.server_port}"
        thread = Thread(target=server.serve_forever)
        thread.start()
        for k, v in dict(
            ISSUER=url,
            TEST_LOOPBACK="1",
            CLIENT_ID="folio",
            REDIRECT_URI="http://localhost/login/oidc/callback",
        ).items():
            monkeypatch.setenv("FOLIO_OIDC_" + k, v)
        try:
            yield url, config
        finally:
            server.shutdown()
            thread.join()


@pytest.mark.parametrize(
    "alter,success",
    [
        ({}, True),
        ({"sub": "unmapped"}, False),
        ({"nonce": "wrong"}, False),
        ({"aud": "other"}, False),
        ({"exp": 1}, False),
        ({"iss": "wrong"}, False),
    ],
)
def test_oidc_real_http_exchange(provider, idp, alter, success):
    url, config = idp
    config["alter"] = alter
    with TestClient(create_app(provider), base_url="http://localhost") as c:
        with Store(provider.directory).connect(write=True) as db:
            add_user(
                db, "Provisioner", "sso.reader", "Auditor", "long-local-test-password"
            )
            db.execute(
                "INSERT INTO oidc_links VALUES(?,?,?)", (url, "subject-x", "sso.reader")
            )
        start = c.get("/login/oidc", follow_redirects=False)
        with httpx.Client(trust_env=False) as browser:
            callback = browser.get(start.headers["location"]).headers["location"]
        resp = c.get(
            callback, headers={"sec-fetch-site": "cross-site"}, follow_redirects=False
        )
        assert resp.status_code == (200 if success else 403)
        if success:
            assert "Continue to Folio" in resp.text
        assert c.get(callback, follow_redirects=False).status_code == 403
        assert c.get("/api/v1/audit").status_code == (200 if success else 401)
        assert c.get("/admin", follow_redirects=False).status_code == (
            403 if success else 303
        )
