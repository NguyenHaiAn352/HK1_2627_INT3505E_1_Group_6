from sqlalchemy import select

from api.database.connection import get_session
from api.models import OAuthLoginTicket


class OAuthLoginTicketRepository:
    def add(self, ticket):
        get_session().add(ticket)
        get_session().flush()
        return ticket

    def find_by_hash(self, ticket_hash, *, for_update=False):
        statement = select(OAuthLoginTicket).where(
            OAuthLoginTicket.ticket_hash == ticket_hash
        )
        if for_update:
            statement = statement.with_for_update()
        return get_session().scalar(statement)
