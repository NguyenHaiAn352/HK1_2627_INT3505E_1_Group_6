"""Authentication service with password hashing and rotating refresh tokens."""

import hashlib
import re
import secrets
import uuid
from datetime import datetime, timedelta, timezone

from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError, VerifyMismatchError
from flask import current_app
from flask_jwt_extended import create_access_token
from sqlalchemy.exc import IntegrityError
from werkzeug.security import check_password_hash

from api.database.connection import transaction
from api.exceptions import ApiError, ErrorCode
from api.models import OAuthLoginTicket, RefreshToken, User, UserIdentity
from api.repositories.oauth_login_ticket_repository import OAuthLoginTicketRepository
from api.repositories.refresh_token_repository import RefreshTokenRepository
from api.repositories.user_identity_repository import UserIdentityRepository
from api.repositories.user_repository import UserReadRepository
from api.repositories.access_token_denylist_repository import AccessTokenDenylistRepository
from api.services.saved_voucher_services import parse_uuid

_password_hasher = PasswordHasher()


def _utcnow():
    return datetime.now(timezone.utc)


def _aware(value):
    return value.replace(tzinfo=timezone.utc) if value.tzinfo is None else value


def _user_data(user):
    return {
        "id": user.id,
        "email": user.email,
        "display_name": user.display_name,
        "role": user.role,
        "created_at": user.created_at,
        "updated_at": user.updated_at,
    }


class AuthService:
    def __init__(self, users=None, tokens=None, identities=None, tickets=None, denylist=None, unit_of_work=transaction):
        self.users = users or UserReadRepository()
        self.tokens = tokens or RefreshTokenRepository()
        self.identities = identities or UserIdentityRepository()
        self.tickets = tickets or OAuthLoginTicketRepository()
        self.denylist = denylist or AccessTokenDenylistRepository()
        self.unit_of_work = unit_of_work

    @staticmethod
    def _access_jwt(user):
        return create_access_token(
            identity=str(user.id),
            additional_claims={"role": user.role},
        )

    @staticmethod
    def _refresh_secret():
        return secrets.token_urlsafe(48)

    @staticmethod
    def _hash_refresh(token):
        return hashlib.sha256(token.encode("utf-8")).hexdigest()

    @staticmethod
    def _refresh_lifetime():
        return timedelta(days=int(current_app.config.get("REFRESH_TOKEN_DAYS", 30)))

    def _new_pair(self, user, family_id=None):
        now = _utcnow()
        raw_refresh = self._refresh_secret()
        token_hash = self._hash_refresh(raw_refresh)
        self.tokens.add(
            RefreshToken(
                user_id=user.id,
                family_id=family_id or uuid.uuid4(),
                token_hash=token_hash,
                expires_at=now + self._refresh_lifetime(),
            )
        )
        access_lifetime = current_app.config["JWT_ACCESS_TOKEN_EXPIRES"]
        if not isinstance(access_lifetime, timedelta):
            access_lifetime = timedelta(seconds=int(access_lifetime))
        return {
            "access_token": self._access_jwt(user),
            "refresh_token": raw_refresh,
            "token_type": "Bearer",
            "expires_in": int(access_lifetime.total_seconds()),
            "refresh_expires_in": int(self._refresh_lifetime().total_seconds()),
        }, token_hash

    def register(self, email, password, display_name=None):
        if self.users.get_by_email(email) is not None:
            raise ApiError(ErrorCode.EMAIL_ALREADY_REGISTERED)

        username_base = re.sub(r"[^a-zA-Z0-9_.-]", "", email.split("@", 1)[0])[:30]
        username = f"{username_base or 'user'}-{uuid.uuid4().hex[:12]}"

        user = User(
            username=username,
            email=email,
            display_name=display_name.strip() if display_name else None,
            password_hash=_password_hasher.hash(password),
            role="USER",
        )
        try:
            with self.unit_of_work():
                self.users.add(user)
        except IntegrityError as exc:
            if self.users.get_by_email(email) is not None:
                raise ApiError(ErrorCode.EMAIL_ALREADY_REGISTERED) from exc
            raise
        return _user_data(user)

    def login(self, email, password):
        user = self.users.get_by_email(email)
        legacy_hash = False
        try:
            valid_password = user is not None and _password_hasher.verify(
                user.password_hash or "", password
            )
        except (InvalidHashError, VerificationError, VerifyMismatchError):
            try:
                valid_password = user is not None and check_password_hash(
                    user.password_hash, password
                )
                legacy_hash = valid_password
            except (TypeError, ValueError):
                valid_password = False
        if not valid_password:
            raise ApiError(ErrorCode.INVALID_CREDENTIALS)

        with self.unit_of_work():
            if legacy_hash:
                user.password_hash = _password_hasher.hash(password)
            pair, _ = self._new_pair(user)
        return pair

    def refresh(self, refresh_token):
        now = _utcnow()
        token_hash = self._hash_refresh(refresh_token)
        pair = None
        failure = False
        with self.unit_of_work():
            token = self.tokens.find_by_hash(token_hash, for_update=True)
            if token is None:
                failure = True
            elif token.revoked_at is not None:
                # A replay invalidates all outstanding tokens in this session family.
                self.tokens.revoke_family(token.family_id, now)
                failure = True
            elif _aware(token.expires_at) <= now:
                token.revoked_at = now
                failure = True
            else:
                user = self.users.get_by_id(token.user_id)
                if user is None:
                    token.revoked_at = now
                    failure = True
                else:
                    token.revoked_at = now
                    pair, replacement_hash = self._new_pair(user, token.family_id)
                    token.replaced_by_hash = replacement_hash
        if failure:
            raise ApiError(ErrorCode.INVALID_REFRESH_TOKEN)
        return pair

    def logout(self, user_id, refresh_token, access_jti=None, access_exp=None):
        user_id = parse_uuid(user_id, ErrorCode.INVALID_ACCESS_TOKEN)
        token_hash = self._hash_refresh(refresh_token)
        with self.unit_of_work():
            token = self.tokens.find_for_user(user_id, token_hash)
            if token is None or token.revoked_at is not None:
                raise ApiError(ErrorCode.REFRESH_TOKEN_NOT_FOUND)
            token.revoked_at = _utcnow()
            if access_jti and access_exp:
                expires_at = datetime.fromtimestamp(int(access_exp), tz=timezone.utc)
                self.denylist.add(user_id, access_jti, expires_at)

    def is_access_token_revoked(self, jti):
        return self.denylist.contains(jti)

    def current_user_for_access_token(self, subject):
        user_id = parse_uuid(subject, ErrorCode.INVALID_ACCESS_TOKEN)
        return self.users.get_by_id(user_id)

    def google_login(self, profile, *, issue_tokens=True):
        identity = self.identities.find("google", profile["sub"])
        if identity is not None:
            user = self.users.get_by_id(identity.user_id)
            if user is None:
                raise ApiError(ErrorCode.INVALID_OAUTH_TOKEN)
        else:
            user = self.users.get_by_email(profile["email"])
            if user is not None:
                raise ApiError(
                    ErrorCode.OAUTH_ACCOUNT_CONFLICT,
                    "Email đã được đăng ký bằng phương thức khác.",
                )

            username_base = re.sub(
                r"[^a-zA-Z0-9_.-]", "", profile["email"].split("@", 1)[0]
            )[:30]
            user = User(
                username=f"{username_base or 'google'}-{uuid.uuid4().hex[:12]}",
                email=profile["email"],
                display_name=(profile.get("name") or "").strip() or None,
                password_hash=None,
                role="USER",
            )
            try:
                with self.unit_of_work():
                    self.users.add(user)
                    self.identities.add(
                        UserIdentity(
                            user_id=user.id,
                            provider="google",
                            provider_subject=profile["sub"],
                        )
                    )
            except IntegrityError as exc:
                identity = self.identities.find("google", profile["sub"])
                if identity is not None:
                    user = self.users.get_by_id(identity.user_id)
                elif self.users.get_by_email(profile["email"]) is not None:
                    raise ApiError(
                        ErrorCode.OAUTH_ACCOUNT_CONFLICT,
                        "Email đã được đăng ký bằng phương thức khác.",
                    ) from exc
                else:
                    raise

        if not issue_tokens:
            return user
        with self.unit_of_work():
            pair, _ = self._new_pair(user)
        return pair

    def create_login_ticket(self, user_id):
        raw_ticket = secrets.token_urlsafe(48)
        ticket_hash = hashlib.sha256(raw_ticket.encode("utf-8")).hexdigest()
        now = _utcnow()
        with self.unit_of_work():
            user = self.users.get_by_id(uuid.UUID(str(user_id)))
            if user is None:
                raise ApiError(ErrorCode.INVALID_LOGIN_TICKET)
            self.tickets.add(
                OAuthLoginTicket(
                    user_id=user.id,
                    ticket_hash=ticket_hash,
                    expires_at=now + timedelta(minutes=3),
                )
            )
        return raw_ticket

    def exchange_login_ticket(self, raw_ticket):
        ticket_hash = hashlib.sha256(raw_ticket.encode("utf-8")).hexdigest()
        now = _utcnow()
        with self.unit_of_work():
            ticket = self.tickets.find_by_hash(ticket_hash, for_update=True)
            if ticket is None or ticket.used_at is not None:
                raise ApiError(ErrorCode.INVALID_LOGIN_TICKET)
            if _aware(ticket.expires_at) <= now:
                ticket.used_at = now
                raise ApiError(ErrorCode.INVALID_LOGIN_TICKET)
            user = self.users.get_by_id(ticket.user_id)
            if user is None:
                ticket.used_at = now
                raise ApiError(ErrorCode.INVALID_LOGIN_TICKET)
            pair, _ = self._new_pair(user)
            ticket.used_at = now
        return pair
