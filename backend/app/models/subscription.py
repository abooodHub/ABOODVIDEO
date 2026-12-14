"""Editable playback plans and auditable user subscription history."""
import uuid
from datetime import datetime
from typing import Optional

from sqlalchemy import BigInteger, Boolean, DateTime, ForeignKey, Index, Integer, String, Text, UniqueConstraint
from sqlalchemy.dialects.postgresql import UUID as PG_UUID, JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base, TimestampMixin


class SubscriptionPlan(Base, TimestampMixin):
    __tablename__ = "subscription_plans"

    id: Mapped[uuid.UUID] = mapped_column(PG_UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    code: Mapped[str] = mapped_column(String(32), unique=True, nullable=False, index=True)
    name: Mapped[str] = mapped_column(String(80), nullable=False)
    description: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    allowed_qualities: Mapped[list] = mapped_column(JSONB, nullable=False)
    allowed_codecs: Mapped[list] = mapped_column(JSONB, nullable=False)
    allow_hdr: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    allow_dolby_vision: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    max_concurrent_streams: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    duration_days: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    policy_version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    subscriptions: Mapped[list["UserSubscription"]] = relationship(back_populates="plan")


class UserSubscription(Base, TimestampMixin):
    __tablename__ = "user_subscriptions"
    __table_args__ = (
        Index("ix_user_subscriptions_user_source_created", "user_id", "source", "created_at"),
        Index("ix_user_subscriptions_source_subject", "source", "external_subject"),
    )

    id: Mapped[uuid.UUID] = mapped_column(PG_UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(PG_UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    plan_id: Mapped[uuid.UUID] = mapped_column(PG_UUID(as_uuid=True), ForeignKey("subscription_plans.id", ondelete="RESTRICT"), nullable=False, index=True)
    status: Mapped[str] = mapped_column(String(16), nullable=False, default="active", index=True)
    starts_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    expires_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True, index=True)
    cancelled_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    source: Mapped[str] = mapped_column(String(24), nullable=False, default="local", server_default="local")
    external_subject: Mapped[Optional[str]] = mapped_column(String(256), nullable=True)
    assigned_by: Mapped[Optional[uuid.UUID]] = mapped_column(PG_UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    note: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    plan: Mapped[SubscriptionPlan] = relationship(back_populates="subscriptions")


class ExternalIdentityLink(Base, TimestampMixin):
    """Stable mapping and monotonic event cursor for a trusted membership provider."""

    __tablename__ = "external_identity_links"
    __table_args__ = (
        UniqueConstraint("provider", "external_subject", name="uq_external_identity_provider_subject"),
        UniqueConstraint("user_id", name="uq_external_identity_user_id"),
    )

    id: Mapped[uuid.UUID] = mapped_column(PG_UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    provider: Mapped[str] = mapped_column(String(128), nullable=False, index=True)
    external_subject: Mapped[str] = mapped_column(String(256), nullable=False)
    user_id: Mapped[uuid.UUID] = mapped_column(PG_UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    last_event_sequence: Mapped[int] = mapped_column(BigInteger, nullable=False, default=0, server_default="0")
    last_event_id: Mapped[Optional[str]] = mapped_column(String(128), nullable=True)
