import os
from datetime import timedelta

class Config:
    BASE_DIR = os.path.dirname(os.path.abspath(__file__))
    DATABASE_PATH = os.path.join(BASE_DIR, 'data', 'grants.db')
    CACHE_DIR = os.path.join(BASE_DIR, 'data', 'cache')
    
    # Cache settings
    CACHE_TIMEOUT_DAYS = 7
    CACHE_TIMEOUT = timedelta(days=CACHE_TIMEOUT_DAYS)
    
    # LMStudio settings
    LMSTUDIO_URL = "http://localhost:1234/v1/chat/completions"
    LMSTUDIO_MODEL = "lfm2-8b-a1b"
    LMSTUDIO_TIMEOUT = 180  # Increased to 3 minutes for large HTML processing + 8K token generation
    
    # Scraper settings
    USER_AGENT = "Mozilla/5.0 (compatible; GrantScraper/1.0; +http://example.com/bot)"
    REQUEST_TIMEOUT = 10
    DELAY_BETWEEN_REQUESTS = 1
    
    # Flask settings
    SECRET_KEY = os.environ.get('SECRET_KEY', 'dev-key-change-in-production')
    DEBUG = os.environ.get('FLASK_DEBUG', 'True').lower() == 'true'
    
    # Pagination
    GRANTS_PER_PAGE = 50
    
    @classmethod
    def ensure_directories(cls):
        os.makedirs(cls.CACHE_DIR, exist_ok=True)
        os.makedirs(os.path.dirname(cls.DATABASE_PATH), exist_ok=True)