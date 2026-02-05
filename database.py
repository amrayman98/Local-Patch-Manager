from sqlalchemy import create_engine, Column, Integer, String, DateTime, ForeignKey, func
from sqlalchemy.ext.declarative import declarative_base
from sqlalchemy.orm import sessionmaker, relationship
from datetime import datetime

import os

# Use environment variable for DB path, default to local file
DB_PATH = os.getenv("DB_PATH", "patch_man.db")
DATABASE_URL = f"sqlite:///{DB_PATH}"

engine = create_engine(DATABASE_URL, connect_args={"check_same_thread": False})
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
Base = declarative_base()

class Patch(Base):
    __tablename__ = "patches"

    id = Column(Integer, primary_key=True, index=True)
    name = Column(String, index=True)
    description = Column(String, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow)
    status = Column(String, default="DRAFT") # DRAFT, DEPLOYED
    
    files = relationship("PatchFile", back_populates="patch", order_by="PatchFile.order_index", cascade="all, delete-orphan")

class PatchFile(Base):
    __tablename__ = "patch_files"

    id = Column(Integer, primary_key=True, index=True)
    patch_id = Column(Integer, ForeignKey("patches.id"))
    file_path = Column(String)
    order_index = Column(Integer)
    
    patch = relationship("Patch", back_populates="files")

def init_db():
    Base.metadata.create_all(bind=engine)
