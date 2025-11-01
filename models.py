from sqlalchemy import create_engine, Column, Integer, String, DateTime, Text, Float, Boolean, ForeignKey, JSON
from sqlalchemy.ext.declarative import declarative_base
from sqlalchemy.orm import relationship, sessionmaker
from datetime import datetime
import hashlib
import json
from config import Config

Base = declarative_base()

class Source(Base):
    __tablename__ = 'sources'
    
    id = Column(Integer, primary_key=True)
    url = Column(String(500), unique=True, nullable=False)
    name = Column(String(200), nullable=False)
    last_scraped = Column(DateTime)
    status = Column(String(50), default='pending')  # pending, success, error, robots_blocked, javascript_required
    error_message = Column(Text)
    robots_allowed = Column(Boolean, default=True)
    grants_count = Column(Integer, default=0)
    custom_prompt_id = Column(Integer, ForeignKey('prompts.id'))
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    
    grants = relationship('Grant', back_populates='source', cascade='all, delete-orphan')
    scrape_history = relationship('ScrapeHistory', back_populates='source', cascade='all, delete-orphan')
    custom_prompt = relationship('Prompt', foreign_keys=[custom_prompt_id])

class Grant(Base):
    __tablename__ = 'grants'
    
    id = Column(Integer, primary_key=True)
    source_id = Column(Integer, ForeignKey('sources.id'), nullable=False)
    grant_key = Column(String(64), unique=True, nullable=False)  # Hash for deduplication
    title = Column(String(500), nullable=False)
    organization = Column(String(300))
    deadline = Column(DateTime)
    open_date = Column(DateTime)
    amount_min = Column(Float)
    amount_max = Column(Float)
    amount_text = Column(String(200))  # Original amount text
    url = Column(String(500))
    eligibility = Column(Text)
    requirements = Column(Text)
    application_process = Column(Text)
    contact_info = Column(Text)
    geographic_restrictions = Column(Text)
    focus_areas = Column(Text)
    description = Column(Text)
    raw_data = Column(JSON)  # Store original parsed data
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    
    source = relationship('Source', back_populates='grants')
    
    @staticmethod
    def generate_grant_key(title, organization, url):
        """Generate a unique key for deduplication"""
        key_string = f"{title or ''}{organization or ''}{url or ''}"
        return hashlib.sha256(key_string.encode()).hexdigest()

class ScrapeHistory(Base):
    __tablename__ = 'scrape_history'
    
    id = Column(Integer, primary_key=True)
    source_id = Column(Integer, ForeignKey('sources.id'), nullable=False)
    timestamp = Column(DateTime, default=datetime.utcnow)
    pages_scraped = Column(Integer, default=0)
    grants_found = Column(Integer, default=0)
    grants_new = Column(Integer, default=0)
    grants_updated = Column(Integer, default=0)
    errors = Column(Text)
    duration_seconds = Column(Float)
    status = Column(String(50))  # completed, failed, partial
    
    source = relationship('Source', back_populates='scrape_history')

class CachedPage(Base):
    __tablename__ = 'cached_pages'
    
    id = Column(Integer, primary_key=True)
    url = Column(String(500), unique=True, nullable=False)
    html_path = Column(String(500), nullable=False)
    cached_at = Column(DateTime, default=datetime.utcnow)
    expires_at = Column(DateTime)
    javascript_required = Column(Boolean, default=False)
    status_code = Column(Integer)
    content_type = Column(String(100))
    
    parsing_results = relationship('ParsingResult', back_populates='cached_page')

class Prompt(Base):
    __tablename__ = 'prompts'
    
    id = Column(Integer, primary_key=True)
    source_id = Column(Integer, ForeignKey('sources.id'), nullable=True)  # Null for default prompt
    name = Column(String(200), nullable=False)
    prompt_template = Column(Text, nullable=False)
    version = Column(Integer, default=1)
    is_default = Column(Boolean, default=False)
    is_active = Column(Boolean, default=True)
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    
    parsing_results = relationship('ParsingResult', back_populates='prompt')

class ParsingResult(Base):
    __tablename__ = 'parsing_results'
    
    id = Column(Integer, primary_key=True)
    cached_page_id = Column(Integer, ForeignKey('cached_pages.id'), nullable=False)
    prompt_id = Column(Integer, ForeignKey('prompts.id'), nullable=False)
    raw_output = Column(Text)
    parsed_data = Column(JSON)
    success = Column(Boolean, default=False)
    error_message = Column(Text)
    timestamp = Column(DateTime, default=datetime.utcnow)
    
    cached_page = relationship('CachedPage', back_populates='parsing_results')
    prompt = relationship('Prompt', back_populates='parsing_results')

# Database setup
def init_db():
    Config.ensure_directories()
    engine = create_engine(f'sqlite:///{Config.DATABASE_PATH}', echo=False)
    Base.metadata.create_all(engine)
    
    Session = sessionmaker(bind=engine)
    session = Session()
    
    # Create default prompt if it doesn't exist
    default_prompt = session.query(Prompt).filter_by(is_default=True).first()
    if not default_prompt:
        default_prompt = Prompt(
            name="Default Grant Parser",
            is_default=True,
            prompt_template="""You are a grant information parser. Extract grant information from the following HTML content.

Return a JSON object with these fields:
- title: The grant title
- organization: The organization offering the grant
- deadline: The application deadline (format: YYYY-MM-DD or null)
- open_date: When applications open (format: YYYY-MM-DD or null)
- amount_min: Minimum grant amount as a number (or null)
- amount_max: Maximum grant amount as a number (or null)
- amount_text: The original grant amount text
- url: The grant application or detail URL
- eligibility: Who can apply (as text)
- requirements: What's required to apply
- application_process: How to apply
- contact_info: Contact information
- geographic_restrictions: Geographic eligibility
- focus_areas: Grant focus areas or categories
- description: Brief description of the grant

For lists of grants, return an array of objects. If information is not available, use null.

HTML Content:
{html_content}

Return only valid JSON, no other text."""
        )
        session.add(default_prompt)
    
    session.commit()
    session.close()
    
    return engine

def get_session():
    engine = create_engine(f'sqlite:///{Config.DATABASE_PATH}', echo=False)
    Session = sessionmaker(bind=engine)
    return Session()