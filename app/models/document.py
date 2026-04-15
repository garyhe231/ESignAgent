from sqlalchemy import Column, Integer, String, ForeignKey
from app.database import Base


class Document(Base):
    __tablename__ = "documents"

    id = Column(Integer, primary_key=True, index=True)
    envelope_id = Column(Integer, ForeignKey("envelopes.id"), nullable=False)
    filename = Column(String(255), nullable=False)       # disk name
    original_filename = Column(String(255), nullable=False)  # display name
    page_count = Column(Integer, nullable=False)
