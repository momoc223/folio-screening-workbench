"""Named local accounts, server-side sessions and role checks on matched routes."""

import hashlib
import os
import re
import secrets
import sqlite3
from datetime import UTC, datetime, timedelta

from argon2 import PasswordHasher
from argon2.exceptions import VerifyMismatchError
from fastapi import HTTPException, Request

from screener.review.audit import event
from screener.storage import now

ROLES = ("Analyst", "Reviewer", "Admin", "Auditor")
STAFF = {"Analyst", "Reviewer", "Admin"}
APPROVERS = {"Reviewer", "Admin"}
HASHER = PasswordHasher()
DUMMY_HASH = HASHER.hash(secrets.token_urlsafe(32))
COOKIE = "folio_session"


def add_user(db, actor, username, role, password):
    username = username.strip().lower()
    if not re.fullmatch(r"[a-z0-9][a-z0-9._-]{1,47}", username) or role not in ROLES:
        raise ValueError(
            "Choose a role and a username of 2–48 letters, digits, dots, underscores or hyphens."
        )
    if not 15 <= len(password) <= 256:
        raise ValueError("Enter a password of 15–256 characters.")
    try:
        db.execute(
            "INSERT INTO users(username,role,password_hash) VALUES (?,?,?)",
            (username, role, HASHER.hash(password)),
        )
    except sqlite3.IntegrityError as exc:
        raise ValueError("That username is already in use.") from exc
    event(db, actor, "user.created", username, role=role)


def bootstrap(store):
    store.initialize()
    with store.connect(write=True) as db:
        if db.execute("SELECT 1 FROM users LIMIT 1").fetchone():
            return
        filename = os.getenv("FOLIO_BOOTSTRAP_PASSWORD_FILE")
        if filename:
            from pathlib import Path

            password = Path(filename).read_text().rstrip("\r\n")
        elif store.postgres:
            raise RuntimeError(
                "Mount FOLIO_BOOTSTRAP_PASSWORD_FILE before first deployment."
            )
        else:
            password = secrets.token_urlsafe(18)
        add_user(db, "Local setup", "admin", "Admin", password)
        if filename:
            return
        print(
            f"First sign-in: admin\nLocal administrator password: {password}\nSave this password in your password manager."
        )


def digest(token):
    return hashlib.sha256(token.encode()).hexdigest()


def login(store, username, password):
    username = username.strip().lower()
    if len(username) > 48:
        return None
    with store.connect(write=True) as db:
        user = db.execute(
            "SELECT * FROM users WHERE username=?", (username,)
        ).fetchone()
        if user and user["locked_until"] > now():
            return None
        try:
            ok = HASHER.verify(
                user["password_hash"] if user else DUMMY_HASH, password[:257]
            )
        except VerifyMismatchError:
            ok = False
        if not (ok and user and user["active"]):
            if user:
                count = user["failures"] + 1
                until = (
                    (datetime.now(UTC) + timedelta(minutes=5)).isoformat()
                    if count >= 5
                    else ""
                )
                db.execute(
                    "UPDATE users SET failures=?,locked_until=? WHERE username=?",
                    (0 if until else count, until, username),
                )
            event(db, username, "login.failed", "account")
            return None
        return issue_session(db, username, "login.success")


def issue_session(db, username, action):
    token = secrets.token_urlsafe(32)
    db.execute("DELETE FROM sessions WHERE expires<=?", (now(),))
    db.execute(
        "INSERT INTO sessions VALUES (?,?,?)",
        (
            digest(token),
            username,
            (datetime.now(UTC) + timedelta(hours=8)).isoformat(),
        ),
    )
    db.execute(
        "UPDATE users SET failures=0,locked_until='' WHERE username=?", (username,)
    )
    event(db, username, action, "account")
    return token


def set_cookie(response, token):
    response.set_cookie(
        COOKIE,
        token,
        httponly=True,
        samesite="strict",
        max_age=28800,
        secure=os.getenv("FOLIO_SECURE_COOKIE") == "1",
    )


def rate_limit(store, client):
    at = datetime.now(UTC)
    since = (at - timedelta(minutes=5)).isoformat()
    key = digest(client)
    with store.connect(write=True) as db:
        db.execute("DELETE FROM login_limits WHERE started<=?", (since,))
        db.execute(
            """INSERT INTO login_limits VALUES(?,?,1) ON CONFLICT(client_hash) DO UPDATE
                     SET attempts=login_limits.attempts+1""",
            (key, at.isoformat()),
        )
        return (
            db.execute(
                "SELECT attempts FROM login_limits WHERE client_hash=?", (key,)
            ).fetchone()[0]
            <= 40
        )


def authorize(request: Request):
    route = request.scope["route"].path
    if route in ("/health", "/login", "/login/oidc", "/login/oidc/callback"):
        return
    token = request.cookies.get(COOKIE, "")
    with request.app.state.store.connect() as db:
        row = db.execute(
            """SELECT u.username,u.role FROM sessions s JOIN users u USING(username)
                       WHERE token_hash=? AND expires>? AND u.active=1""",
            (digest(token), now()),
        ).fetchone()
    if not row:
        if request.method == "GET" and not route.startswith("/api/"):
            raise HTTPException(303, headers={"Location": "/login"})
        raise HTTPException(401, "Sign in to continue.")
    request.state.user = dict(row)
    role = row["role"]
    allowed = set(ROLES)
    if route.startswith("/admin") or (
        route == "/policies" and request.method == "POST"
    ):
        allowed = {"Admin"}
    elif route in ("/audit", "/api/v1/audit"):
        allowed = {"Auditor", "Admin"}
    elif request.method != "GET" and route != "/logout":
        allowed = STAFF
    if role not in allowed:
        raise HTTPException(403, "Your role cannot perform this action.")


def change_access(db, actor, username, role, active):
    if role not in ROLES:
        raise ValueError("Choose a local role.")
    if username == actor and (role != "Admin" or not active):
        raise ValueError("Keep your own administrator account active.")
    prior = db.execute(
        "SELECT role,active FROM users WHERE username=?", (username,)
    ).fetchone()
    if not prior:
        raise ValueError("Unknown account.")
    db.execute(
        "UPDATE users SET role=?,active=? WHERE username=?",
        (role, int(active), username),
    )
    db.execute("DELETE FROM sessions WHERE username=?", (username,))
    event(
        db,
        actor,
        "user.access",
        username,
        old_role=prior["role"],
        role=role,
        active=active,
    )
