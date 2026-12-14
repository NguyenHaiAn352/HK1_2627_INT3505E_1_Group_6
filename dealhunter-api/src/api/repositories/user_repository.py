from sqlalchemy import func, or_, select

from api.database.connection import get_session
from api.models import User


class UserReadRepository:
    def exists(self, user_id):
        return get_session().get(User, user_id) is not None

    def get_by_id(self, user_id):
        return get_session().get(User, user_id)

    def get_by_email(self, email):
        return get_session().scalar(select(User).where(User.email == email))

    def username_exists(self, username):
        return get_session().scalar(
            select(User.id).where(User.username == username).limit(1)
        ) is not None

    def add(self, user):
        session = get_session()
        session.add(user)
        session.flush()
        return user

    def list_users(self, *, page, per_page, search=None):
        statement = select(User)
        if search:
            term = f"%{search.strip()}%"
            statement = statement.where(
                or_(User.email.ilike(term), User.username.ilike(term), User.display_name.ilike(term))
            )
        session = get_session()
        total = session.scalar(select(func.count()).select_from(statement.subquery())) or 0
        items = session.scalars(
            statement.order_by(User.created_at.desc(), User.id.desc())
            .offset((page - 1) * per_page)
            .limit(per_page)
        ).all()
        return {"items": items, "page": page, "per_page": per_page, "total": total}

    def update_display_name(self, user_id, display_name):
        user = self.get_by_id(user_id)
        if user is None:
            return None
        user.display_name = display_name
        get_session().flush()
        return user

    def delete(self, user_id):
        user = self.get_by_id(user_id)
        if user is None:
            return False
        get_session().delete(user)
        get_session().flush()
        return True
