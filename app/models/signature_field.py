from sqlalchemy import Column, Integer, String, Float, Boolean, ForeignKey
from app.database import Base


class SignatureField(Base):
    __tablename__ = "signature_fields"

    id = Column(Integer, primary_key=True, index=True)
    document_id = Column(Integer, ForeignKey("documents.id"), nullable=False)
    recipient_id = Column(Integer, ForeignKey("recipients.id"), nullable=False)
    field_type = Column(String(20), nullable=False)  # signature/initials/date/text/checkbox
    page = Column(Integer, nullable=False)            # 0-indexed
    x = Column(Float, nullable=False)                 # 0.0–1.0 fraction of page width
    y = Column(Float, nullable=False)                 # 0.0–1.0 fraction of page height
    width = Column(Float, nullable=False)
    height = Column(Float, nullable=False)
    required = Column(Boolean, default=True)
    label = Column(String(255), nullable=True)
