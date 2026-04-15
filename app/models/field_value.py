from sqlalchemy import Column, Integer, String, Text, DateTime, ForeignKey, UniqueConstraint
from sqlalchemy.sql import func
from app.database import Base


class FieldValue(Base):
    __tablename__ = "field_values"

    id = Column(Integer, primary_key=True, index=True)
    field_id = Column(Integer, ForeignKey("signature_fields.id"), nullable=False)
    recipient_id = Column(Integer, ForeignKey("recipients.id"), nullable=False)
    value = Column(Text, nullable=False)  # Text (unbounded) — holds base64 data URIs
    signed_at = Column(DateTime, server_default=func.now())
    ip_address = Column(String(45), nullable=True)

    __table_args__ = (
        UniqueConstraint("field_id", "recipient_id", name="uq_field_recipient"),
    )
