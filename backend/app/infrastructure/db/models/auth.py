from sqlalchemy import BigInteger, ForeignKey, String
from sqlalchemy.orm import Mapped, mapped_column

from backend.app.infrastructure.db.database import Base


class GrantORM(Base):
    """An active token pair or a pending one-time password change."""

    __tablename__ = "auth_grants"
    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), index=True
    )
    nonce: Mapped[str] = mapped_column(String(36), unique=True)
    expires: Mapped[int] = mapped_column(BigInteger, index=True)


class LoginWindowORM(Base):
    __tablename__ = "login_windows"
    ip: Mapped[str] = mapped_column(String(64), unique=True)
    attempts: Mapped[int]
    started: Mapped[int] = mapped_column(BigInteger)
    blocked_until: Mapped[int] = mapped_column(BigInteger)
