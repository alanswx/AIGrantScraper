import os
import hashlib
from datetime import datetime, timedelta
from pathlib import Path
from config import Config
from models import CachedPage, get_session

class CacheManager:
    def __init__(self):
        self.cache_dir = Config.CACHE_DIR
        os.makedirs(self.cache_dir, exist_ok=True)
    
    def _get_cache_path(self, url):
        """Generate a file path for cached HTML"""
        url_hash = hashlib.md5(url.encode()).hexdigest()
        return os.path.join(self.cache_dir, f"{url_hash}.html")
    
    def is_cached(self, url):
        """Check if URL is cached and not expired"""
        session = get_session()
        try:
            cached = session.query(CachedPage).filter_by(url=url).first()
            if not cached:
                return False
            
            # Check if cache has expired
            if cached.expires_at and cached.expires_at < datetime.utcnow():
                return False
            
            # Check if file still exists
            if not os.path.exists(cached.html_path):
                return False
            
            return True
        finally:
            session.close()
    
    def save(self, url, html_content, status_code=200, content_type='text/html', 
             javascript_required=False, cache_duration_days=None):
        """Save HTML content to cache"""
        if cache_duration_days is None:
            cache_duration_days = Config.CACHE_TIMEOUT_DAYS
        
        cache_path = self._get_cache_path(url)
        
        # Write HTML to file
        with open(cache_path, 'w', encoding='utf-8') as f:
            f.write(html_content)
        
        # Update database
        session = get_session()
        try:
            cached = session.query(CachedPage).filter_by(url=url).first()
            
            if not cached:
                cached = CachedPage(url=url)
            
            cached.html_path = cache_path
            cached.cached_at = datetime.utcnow()
            cached.expires_at = datetime.utcnow() + timedelta(days=cache_duration_days)
            cached.status_code = status_code
            cached.content_type = content_type
            cached.javascript_required = javascript_required
            
            session.add(cached)
            session.commit()
            
            return cached.id
        finally:
            session.close()
    
    def get(self, url):
        """Retrieve cached HTML content"""
        session = get_session()
        try:
            cached = session.query(CachedPage).filter_by(url=url).first()
            
            if not cached:
                return None
            
            # Check expiration
            if cached.expires_at and cached.expires_at < datetime.utcnow():
                return None
            
            # Read HTML from file
            if os.path.exists(cached.html_path):
                with open(cached.html_path, 'r', encoding='utf-8') as f:
                    return {
                        'html': f.read(),
                        'cached_at': cached.cached_at,
                        'expires_at': cached.expires_at,
                        'javascript_required': cached.javascript_required,
                        'id': cached.id
                    }
            
            return None
        finally:
            session.close()
    
    def get_by_id(self, cache_id):
        """Retrieve cached HTML by cache ID"""
        session = get_session()
        try:
            cached = session.query(CachedPage).filter_by(id=cache_id).first()
            
            if not cached:
                return None
            
            # Read HTML from file
            if os.path.exists(cached.html_path):
                with open(cached.html_path, 'r', encoding='utf-8') as f:
                    return {
                        'html': f.read(),
                        'url': cached.url,
                        'cached_at': cached.cached_at,
                        'expires_at': cached.expires_at,
                        'javascript_required': cached.javascript_required,
                        'id': cached.id
                    }
            
            return None
        finally:
            session.close()
    
    def clear_expired(self):
        """Remove expired cache entries"""
        session = get_session()
        try:
            expired = session.query(CachedPage).filter(
                CachedPage.expires_at < datetime.utcnow()
            ).all()
            
            for cached in expired:
                # Delete file
                if os.path.exists(cached.html_path):
                    os.remove(cached.html_path)
                
                # Delete database entry
                session.delete(cached)
            
            session.commit()
            
            return len(expired)
        finally:
            session.close()
    
    def clear_all(self):
        """Clear all cache"""
        session = get_session()
        try:
            # Delete all files
            for file in Path(self.cache_dir).glob('*.html'):
                file.unlink()
            
            # Delete all database entries
            session.query(CachedPage).delete()
            session.commit()
        finally:
            session.close()
    
    def get_all_cached(self):
        """Get all cached pages info"""
        session = get_session()
        try:
            cached_pages = session.query(CachedPage).order_by(CachedPage.cached_at.desc()).all()
            return [
                {
                    'id': c.id,
                    'url': c.url,
                    'cached_at': c.cached_at,
                    'expires_at': c.expires_at,
                    'javascript_required': c.javascript_required
                }
                for c in cached_pages
            ]
        finally:
            session.close()