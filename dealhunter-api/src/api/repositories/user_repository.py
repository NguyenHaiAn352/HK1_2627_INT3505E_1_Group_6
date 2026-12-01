from api.database.connection import get_session
from api.models import User


class UserReadRepository:
    def exists(self, user_id):
        return get_session().get(User, user_id) is not None
