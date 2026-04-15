from sqlalchemy import Column, Integer, String, DateTime, ForeignKey
from app.database import Base


class Recipient(Base):
    __tablename__ = "recipients"

    id = Column(Integer, primary_key=True, index=True)
    envelope_id = Column(Integer, ForeignKey("envelopes.id"), nullable=False)
    name = Column(String(255), nullable=False)
    email = Column(String(255), nullable=False)
    signing_order = Column(Integer, default=1)
    status = Column(String(20), default="pending")  # pending / signed
    token = Column(String(64), unique=True, nullable=False)
    signed_at = Column(DateTime, nullable=True)
