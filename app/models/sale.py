from sqlalchemy import Column, Integer, String, Float, Date
from app.database import Base

class Sale(Base):
    __tablename__ = "sales_data"

    id = Column(Integer, primary_key=True, index=True)
    date = Column(Date, nullable=False)
    product = Column(String, index=True, nullable=False)
    category = Column(String, index=True, nullable=False)
    revenue = Column(Float, nullable=False)
    units = Column(Integer, nullable=False)
    region = Column(String, index=True, nullable=False)
