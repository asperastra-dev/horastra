from sqlalchemy import Column, Integer, JSON, String

from app.db.database import Base


class AISettings(Base):
    """
    LLM chosen in the app. Singleton - only one row (id=1).
    API keys are never stored here, see services/api_keys.py
    """
    __tablename__ = "ai_settings"

    id = Column(Integer, primary_key=True)
    provider = Column(String, nullable=False)
    models = Column(JSON, nullable=False, default=dict)  # {provider id: model name}
