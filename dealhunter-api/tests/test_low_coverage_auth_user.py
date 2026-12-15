from contextlib import nullcontext
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
from uuid import uuid4

import pytest
from argon2.exceptions import VerifyMismatchError
from flask import Flask
from sqlalchemy.exc import IntegrityError

from api.exceptions import ApiError, ErrorCode
from api.extensions import db, jwt
from api.models import RefreshToken, User
from api.repositories.user_repository import UserReadRepository
from api.services.auth_service import AuthService
from api.services.user_service import UserService


class FakeUsers:
    def __init__(self, users=(), email=None):
        self.users = {str(user.id): user for user in users}
        self.email_user = email

    def get_by_email(self, email):
        if self.email_user is not None:
            return self.email_user
        return next((u for u in self.users.values() if u.email == email), None)

    def get_by_id(self, user_id):
        return self.users.get(str(user_id))

    def add(self, user):
        self.users[str(user.id)] = user
        return user

    def exists(self, user_id):
        return str(user_id) in self.users

    def list_users(self, **kwargs):
        return {"items": list(self.users.values()), "page": 1, "per_page": 20, "total": len(self.users)}

    def update_display_name(self, user_id, display_name):
        user = self.get_by_id(user_id)
        if user is None:
            return None
        user.display_name = display_name
        return user

    def delete(self, user_id):
        return self.users.pop(str(user_id), None) is not None


class FakeTokens:
    def __init__(self):
        self.tokens = []
        self.revoked_families = []

    def add(self, token):
        self.tokens.append(token)
        return token

    def find_by_hash(self, token_hash, for_update=False):
        return next((token for token in self.tokens if token.token_hash == token_hash), None)

    def revoke_family(self, family_id, at):
        self.revoked_families.append((family_id, at))
        for token in self.tokens:
            if token.family_id == family_id:
                token.revoked_at = at
        return len(self.tokens)

    def find_for_user(self, user_id, token_hash):
        return next(
            (
                token
                for token in self.tokens
                if str(token.user_id) == str(user_id)
                and token.token_hash == token_hash
            ),
            None,
        )


class FakeIdentity:
    def __init__(self, identity=None):
        self.identity = identity
        self.added = []

    def find(self, provider, subject):
        if self.identity is not None and (
            self.identity.provider == provider
            and self.identity.provider_subject == subject
        ):
            return self.identity
        return None

    def add(self, identity):
        self.added.append(identity)


class FakeTickets:
    def __init__(self, ticket=None):
        self.ticket = ticket
        self.added = []

    def add(self, ticket):
        self.added.append(ticket)

    def find_by_hash(self, token_hash, for_update=False):
        if self.ticket is not None:
            stored_hash = getattr(
                self.ticket,
                "ticket_hash",
                getattr(self.ticket, "token_hash", None),
            )
            if stored_hash == token_hash:
                return self.ticket
        return None


class FakeDenylist:
    def __init__(self):
        self.items = []

    def add(self, user_id, jti, expires_at):
        self.items.append((user_id, jti, expires_at))

    def contains(self, jti):
        return any(item[1] == jti for item in self.items)


@pytest.fixture
def app():
    app = Flask(__name__)
    app.config.update(
        TESTING=True,
        SQLALCHEMY_DATABASE_URI="sqlite:///:memory:",
        SQLALCHEMY_TRACK_MODIFICATIONS=False,
        JWT_SECRET_KEY="test-secret-key-at-least-32-characters",
        JWT_ACCESS_TOKEN_EXPIRES=timedelta(minutes=15),
        REFRESH_TOKEN_DAYS=30,
    )
    db.init_app(app)
    jwt.init_app(app)
    with app.app_context():
        db.create_all()
    yield app


def make_user():
    user = User(
        id=uuid4(),
        username="test-user",
        email="test@example.com",
        display_name="Test User",
        password_hash=None,
        role="USER",
    )
    return user


def test_auth_register_duplicate_and_success(app):
    existing = make_user()
    users = FakeUsers([existing])
    service = AuthService(users=users, unit_of_work=lambda: nullcontext())

    with app.app_context():
        with pytest.raises(ApiError) as exc:
            service.register("test@example.com", "Password123!")
        assert exc.value.status == 409

        new_user = service.register("new@example.com", "Password123!", "New User")
        assert new_user["email"] == "new@example.com"
        assert new_user["role"] == "USER"


def test_auth_register_integrity_error_duplicate(app):
    class ConflictingUsers(FakeUsers):
        def add(self, user):
            raise IntegrityError("INSERT", {}, Exception("duplicate"))

    existing = make_user()
    users = ConflictingUsers([existing])
    service = AuthService(users=users, unit_of_work=lambda: nullcontext())

    with app.app_context():
        with pytest.raises(ApiError) as exc:
            service.register("test@example.com", "Password123!")
        assert exc.value.status == 409


def test_auth_login_invalid_and_login_success(app, monkeypatch):
    user = make_user()
    user.password_hash = "argon2-valid-hash"
    users = FakeUsers([user])
    tokens = FakeTokens()
    service = AuthService(users=users, tokens=tokens, unit_of_work=lambda: nullcontext())

    hasher = SimpleNamespace(
        verify=lambda *_: True,
        hash=lambda *_: "new-argon2-hash",
    )
    monkeypatch.setattr("api.services.auth_service._password_hasher", hasher)
    with app.app_context():
        monkeypatch.setattr("api.services.auth_service.create_access_token", lambda **_: "access-token")
        pair = service.login("test@example.com", "Password123!")
        assert pair["access_token"] == "access-token"
        assert pair["refresh_token"]
        assert len(tokens.tokens) == 1

        hasher.verify = lambda *_: (_ for _ in ()).throw(VerifyMismatchError())
        monkeypatch.setattr(
            "api.services.auth_service.check_password_hash",
            lambda *_: False,
        )
        with pytest.raises(ApiError) as exc:
            service.login("test@example.com", "wrong")
        assert exc.value.status == 401


def test_auth_refresh_branches(app, monkeypatch):
    user = make_user()
    users = FakeUsers([user])
    tokens = FakeTokens()
    service = AuthService(users=users, tokens=tokens, unit_of_work=lambda: nullcontext())

    monkeypatch.setattr("api.services.auth_service.create_access_token", lambda **_: "access-token")
    with app.app_context():
        with pytest.raises(ApiError):
            service.refresh("missing")

        family = uuid4()
        raw = "valid-refresh"
        token = RefreshToken(
            id=uuid4(),
            user_id=user.id,
            family_id=family,
            token_hash=service._hash_refresh(raw),
            expires_at=datetime.now(timezone.utc) + timedelta(minutes=5),
        )
        tokens.add(token)
        pair = service.refresh(raw)
        assert pair["access_token"] == "access-token"
        assert token.revoked_at is not None

        replay = "replay-refresh"
        replay_token = RefreshToken(
            id=uuid4(),
            user_id=user.id,
            family_id=uuid4(),
            token_hash=service._hash_refresh(replay),
            expires_at=datetime.now(timezone.utc) + timedelta(minutes=5),
            revoked_at=datetime.now(timezone.utc),
        )
        tokens.add(replay_token)
        with pytest.raises(ApiError):
            service.refresh(replay)


def test_auth_expired_refresh_logout_and_revocation(app):
    user = make_user()
    users = FakeUsers([user])
    tokens = FakeTokens()
    denylist = FakeDenylist()
    service = AuthService(
        users=users,
        tokens=tokens,
        denylist=denylist,
        unit_of_work=lambda: nullcontext(),
    )

    with app.app_context():
        raw = "expired-refresh"
        token = RefreshToken(
            id=uuid4(),
            user_id=user.id,
            family_id=uuid4(),
            token_hash=service._hash_refresh(raw),
            expires_at=datetime.now(timezone.utc) - timedelta(seconds=1),
        )
        tokens.add(token)
        with pytest.raises(ApiError):
            service.refresh(raw)

        logout_raw = "logout-refresh"
        logout_token = RefreshToken(
            id=uuid4(),
            user_id=user.id,
            family_id=uuid4(),
            token_hash=service._hash_refresh(logout_raw),
            expires_at=datetime.now(timezone.utc) + timedelta(minutes=5),
        )
        tokens.add(logout_token)
        service.logout(str(user.id), logout_raw, "jti-123", int(datetime.now(timezone.utc).timestamp()) + 300)
        assert logout_token.revoked_at is not None
        assert service.is_access_token_revoked("jti-123")


def test_auth_google_login_new_existing_conflict(app):
    user = make_user()
    users = FakeUsers([])
    identities = FakeIdentity()
    tickets = FakeTickets()
    tokens = FakeTokens()
    service = AuthService(
        users=users,
        tokens=tokens,
        identities=identities,
        tickets=tickets,
        unit_of_work=lambda: nullcontext(),
    )

    with app.app_context():
        profile = {"sub": "google-1", "email": "google@example.com", "name": "Google User"}
        created = service.google_login(profile, issue_tokens=False)
        assert created.email == "google@example.com"
        assert len(identities.added) == 1

        existing_identity = SimpleNamespace(user_id=user.id, provider="google", provider_subject="google-2")
        existing_users = FakeUsers([user])
        existing_users.email_user = user
        identity_service = AuthService(
            users=existing_users,
            tokens=FakeTokens(),
            identities=FakeIdentity(existing_identity),
            unit_of_work=lambda: nullcontext(),
        )
        assert identity_service.google_login(
            {"sub": "google-2", "email": "other@example.com"},
            issue_tokens=False,
        ) is user

        conflict_service = AuthService(
            users=FakeUsers([user]),
            identities=FakeIdentity(),
            unit_of_work=lambda: nullcontext(),
        )
        with pytest.raises(ApiError) as exc:
            conflict_service.google_login(
                {"sub": "new-sub", "email": "test@example.com"},
                issue_tokens=False,
            )
        assert exc.value.status == 409


def test_login_ticket_create_and_exchange(app):
    user = make_user()
    users = FakeUsers([user])
    tickets = FakeTickets()
    tokens = FakeTokens()
    service = AuthService(
        users=users,
        tickets=tickets,
        tokens=tokens,
        unit_of_work=lambda: nullcontext(),
    )

    with app.app_context():
        raw = service.create_login_ticket(str(user.id))
        assert raw
        assert len(tickets.added) == 1

        ticket = SimpleNamespace(
            ticket_hash=tickets.added[0].ticket_hash,
            used_at=None,
            expires_at=datetime.now(timezone.utc) + timedelta(minutes=2),
            user_id=user.id,
        )
        tickets.ticket = ticket
        pair = service.exchange_login_ticket(raw)
        assert pair["refresh_token"]
        assert ticket.used_at is not None

        with pytest.raises(ApiError):
            service.exchange_login_ticket("unknown-ticket")


def test_user_repository_and_service(app):
    with app.app_context():
        db.session.add_all([
            User(username="alpha", email="alpha@example.com", password_hash=None, role="USER"),
            User(username="beta", email="beta@example.com", display_name="Beta", password_hash=None, role="USER"),
        ])
        db.session.commit()

        repo = UserReadRepository()
        users = repo.list_users(page=1, per_page=10, search="alpha")
        assert users["total"] == 1
        assert repo.username_exists("alpha")

        user = repo.get_by_email("alpha@example.com")
        assert repo.update_display_name(user.id, "Alpha Updated").display_name == "Alpha Updated"
        assert repo.delete(user.id) is True
        assert repo.delete(user.id) is False

        fake = FakeUsers([make_user()])
        service = UserService(repository=fake, unit_of_work=lambda: nullcontext())
        user = next(iter(fake.users.values()))
        assert service.get_user(str(user.id))["email"] == user.email
        assert service.update_user(str(user.id), "Updated")["display_name"] == "Updated"
