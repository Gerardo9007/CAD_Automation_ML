from sqlalchemy import Column, String, Integer, Float, JSON, DateTime, Boolean
from sqlalchemy.sql import func

from app.database import Base


class Drawing(Base):
    __tablename__ = "drawings"

    drawing_id = Column(String, primary_key=True)
    revision = Column(String, nullable=False, default="R1")
    filename = Column(String, nullable=False)
    source_format = Column(String, nullable=False, default="DXF")
    order_qty = Column(Integer, nullable=False, default=1)
    urgency_level = Column(String, nullable=False, default="NORMAL")

    stage = Column(String, nullable=False, default="UPLOADED")
    # UPLOADED -> VERIFIED -> BOM_READY -> BOM_APPROVED -> QUOTE_READY -> QUOTE_APPROVED -> FEEDBACK_DONE

    parsing_json = Column(JSON, nullable=True)      # CAD parsing result (dev-cad-parsing.md schema)
    vision_json = Column(JSON, nullable=True)        # mock vision/OCR agreement + field_confidence
    verification_json = Column(JSON, nullable=True)  # human-corrected counts
    feature_json = Column(JSON, nullable=True)       # feature_engine output
    bom_json = Column(JSON, nullable=True)           # rule_engine BOM/Routing output
    bom_approval = Column(String, nullable=False, default="PENDING")  # PENDING/APPROVED/REJECTED
    quote_json = Column(JSON, nullable=True)         # cost_engine output
    quote_approval = Column(String, nullable=False, default="PENDING")
    feedback_json = Column(JSON, nullable=True)      # actual vs estimate

    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())
