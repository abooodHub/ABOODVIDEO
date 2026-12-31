"""Persistent viewer progress and visual review evidence."""
import uuid
from sqlalchemy import func, BigInteger, DateTime, Float, ForeignKey, Integer, String, Index
from sqlalchemy.dialects.postgresql import UUID, JSONB
from sqlalchemy.orm import Mapped, mapped_column
from app.models.base import Base, utc_now


class ViewerProgress(Base):
    __tablename__ = "viewer_progress"
    viewer_key: Mapped[str] = mapped_column(String(64), primary_key=True)
    video_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("videos.id", ondelete="CASCADE"), primary_key=True)
    position: Mapped[float] = mapped_column(Float, nullable=False)
    duration: Mapped[float] = mapped_column(Float, nullable=False)
    session_started_at: Mapped[int] = mapped_column(BigInteger, nullable=False)
    session_key: Mapped[str] = mapped_column(String(64), nullable=False)
    sequence: Mapped[int] = mapped_column(BigInteger, nullable=False)
    updated_at: Mapped[object] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False)


class VisualFingerprintRecord(Base):
    __tablename__ = "visual_fingerprint_records"
    video_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("videos.id", ondelete="CASCADE"), primary_key=True)
    generation_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    version: Mapped[int] = mapped_column(Integer, nullable=False)
    fingerprint: Mapped[dict] = mapped_column(JSONB, nullable=False)
    indexed_at: Mapped[object] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False)


class VisualReviewMatch(Base):
    __tablename__ = "visual_review_matches"
    __table_args__ = (Index("ix_visual_review_scan_score", "scan_id", "similarity"), Index("ix_review_created", "created_at"))
    created_at: Mapped[object] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    scan_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True)
    left_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("videos.id", ondelete="CASCADE"), primary_key=True)
    right_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("videos.id", ondelete="CASCADE"), primary_key=True)
    left_generation_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    right_generation_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    similarity: Mapped[float] = mapped_column(Float, nullable=False)
    matched: Mapped[int] = mapped_column(Integer, nullable=False)
    compared: Mapped[int] = mapped_column(Integer, nullable=False)
