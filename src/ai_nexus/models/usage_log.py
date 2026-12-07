import uuid
from datetime import datetime
from typing import TYPE_CHECKING

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    Uuid,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from ai_nexus.db.base import Base

if TYPE_CHECKING:
    from ai_nexus.models.api_key import ApiKey
    from ai_nexus.models.user import User


class UsageLog(Base):
    __tablename__ = "usage_logs"

    __table_args__ = (
        Index(
            "ix_usage_logs_user_created",
            "user_id",
            "created_at",
        ),
        CheckConstraint(
            "input_tokens >= 0",
            name="ck_usage_input_tokens",
        ),
        CheckConstraint(
            "output_tokens >= 0",
            name="ck_usage_output_tokens",
        ),
        CheckConstraint(
            "latency_ms >= 0",
            name="ck_usage_latency",
        ),
        CheckConstraint(
            "status IN ('success', 'failed')",
            name="ck_usage_status",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        Uuid,
        primary_key=True,
        default=uuid.uuid4,
    )

    user_id: Mapped[uuid.UUID] = mapped_column(
        Uuid,
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
    )

    api_key_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid,
        ForeignKey("api_keys.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )

    provider: Mapped[str] = mapped_column(
        String(50),
        nullable=False,
    )

    model: Mapped[str] = mapped_column(
        String(100),
        nullable=False,
    )

    input_tokens: Mapped[int | None] = mapped_column(
        Integer,
        nullable=True,
    )

    output_tokens: Mapped[int | None] = mapped_column(
        Integer,
        nullable=True,
    )

    latency_ms: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
    )

    status: Mapped[str] = mapped_column(
        String(20),
        nullable=False,
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )
    user: Mapped["User"] = relationship(
        back_populates="usage_logs",
        lazy="raise",
    )
    api_key: Mapped["ApiKey | None"] = relationship(
        back_populates="usage_logs",
        lazy="raise",
    )
