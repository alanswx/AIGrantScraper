import requests
from bs4 import BeautifulSoup
from urllib.parse import urljoin, urlparse
from urllib.robotparser import RobotFileParser
import time
from datetime import datetime
import re
import traceback
from config import Config
from cache_manager import CacheManager
from llm_parser import LLMParser
from models import Source, Grant, ScrapeHistory, get_session

class GrantScraper:
    def __init__(self):
        self.cache_manager = CacheManager()
        self.llm_parser = LLMParser()
        self.session = requests.Session()
        self.session.headers.update({
            'User-Agent': Config.USER_AGENT
        })
        self.delay = Config.DELAY_BETWEEN_REQUESTS
    
    def check_robots_txt(self, url):
        """Check if URL is allowed by robots.txt"""
        try:
            parsed_url = urlparse(url)
            robots_url = f"{parsed_url.scheme}://{parsed_url.netloc}/robots.txt"
            
            rp = RobotFileParser()
            rp.set_url(robots_url)
            rp.read()
            
            return rp.can_fetch(Config.USER_AGENT, url)
        except:
            # If we can't check robots.txt, assume it's allowed
            return True
    
    def fetch_page(self, url, use_cache=True):
        """Fetch a page, using cache if available"""
        # Check cache first
        if use_cache and self.cache_manager.is_cached(url):
            cached = self.cache_manager.get(url)
            if cached:
                return cached['html'], cached['id'], True
        
        # Check robots.txt
        if not self.check_robots_txt(url):
            return None, None, False
        
        # Fetch the page
        time.sleep(self.delay)  # Rate limiting
        
        try:
            response = self.session.get(url, timeout=Config.REQUEST_TIMEOUT)
            response.raise_for_status()
            
            # Check if JavaScript is likely required
            js_required = self._detect_javascript_requirement(response.text)
            
            # Save to cache
            cache_id = self.cache_manager.save(
                url, 
                response.text, 
                response.status_code,
                response.headers.get('content-type', 'text/html'),
                js_required
            )
            
            return response.text, cache_id, False
            
        except requests.RequestException as e:
            raise Exception(f"Failed to fetch {url}: {str(e)}")
    
    def _detect_javascript_requirement(self, html):
        """Detect if JavaScript is likely required for content"""
        soup = BeautifulSoup(html, 'html.parser')
        
        # Common indicators that JavaScript is required
        indicators = [
            # React/Vue/Angular apps
            soup.find('div', id='root'),
            soup.find('div', id='app'),
            soup.find('app-root'),
            
            # Common loading messages
            soup.find(string=re.compile(r'JavaScript.*required|Enable.*JavaScript', re.I)),
            
            # Minimal body content
            len(soup.find('body').get_text(strip=True)) < 100,
            
            # Lots of script tags but little content
            len(soup.find_all('script')) > 10 and len(soup.find('body').get_text(strip=True)) < 500
        ]
        
        return any(indicators)
    
    def extract_links(self, html, base_url):
        """Extract relevant links from HTML"""
        soup = BeautifulSoup(html, 'html.parser')
        links = {
            'next_page': None,
            'grant_details': []
        }
        
        # Look for pagination links
        next_patterns = [
            ('a', {'text': re.compile(r'next|→|»', re.I)}),
            ('a', {'class': re.compile(r'next|pagination.*next', re.I)}),
            ('a', {'aria-label': re.compile(r'next', re.I)})
        ]
        
        for tag, attrs in next_patterns:
            next_link = soup.find(tag, attrs)
            if next_link and next_link.get('href'):
                links['next_page'] = urljoin(base_url, next_link['href'])
                break
        
        # Look for grant detail links
        # This is a heuristic - might need adjustment based on specific sites
        detail_patterns = [
            ('a', {'text': re.compile(r'view|details|more|apply|read more', re.I)}),
            ('a', {'class': re.compile(r'grant.*link|detail.*link', re.I)})
        ]
        
        for tag, attrs in detail_patterns:
            detail_links = soup.find_all(tag, attrs, limit=20)
            for link in detail_links:
                href = link.get('href')
                if href:
                    full_url = urljoin(base_url, href)
                    if full_url not in links['grant_details']:
                        links['grant_details'].append(full_url)
        
        return links
    
    def scrape_source(self, source_id, max_pages=10, follow_details=True):
        """Scrape a grant source"""
        db_session = get_session()
        
        try:
            source = db_session.query(Source).get(source_id)
            if not source:
                raise ValueError(f"Source {source_id} not found")
            
            start_time = datetime.utcnow()
            scrape_history = ScrapeHistory(
                source_id=source_id,
                timestamp=start_time
            )
            
            pages_scraped = 0
            grants_found = 0
            grants_new = 0
            grants_updated = 0
            errors = []
            
            # Check robots.txt first
            if not self.check_robots_txt(source.url):
                source.robots_allowed = False
                source.status = 'robots_blocked'
                source.error_message = 'Blocked by robots.txt'
                db_session.commit()
                return {
                    'status': 'blocked',
                    'message': 'Blocked by robots.txt'
                }
            
            source.robots_allowed = True
            
            # Start scraping
            urls_to_scrape = [source.url]
            scraped_urls = set()
            
            while urls_to_scrape and pages_scraped < max_pages:
                url = urls_to_scrape.pop(0)
                
                if url in scraped_urls:
                    continue
                
                try:
                    # Fetch page
                    html, cache_id, from_cache = self.fetch_page(url)
                    
                    if not html:
                        errors.append(f"Failed to fetch {url}")
                        continue
                    
                    scraped_urls.add(url)
                    pages_scraped += 1
                    
                    # Parse grants
                    try:
                        parsed_grants = self.llm_parser.parse_html(
                            html, 
                            source_id=source_id,
                            cache_id=cache_id
                        )
                        
                        # Save grants to database
                        for grant_data in parsed_grants:
                            if not grant_data or not grant_data.get('title'):
                                continue
                            
                            # Generate grant key for deduplication
                            grant_key = Grant.generate_grant_key(
                                grant_data['title'],
                                grant_data.get('organization'),
                                grant_data.get('url')
                            )
                            
                            # Check if grant already exists
                            existing_grant = db_session.query(Grant).filter_by(
                                grant_key=grant_key
                            ).first()
                            
                            if existing_grant:
                                # Update existing grant
                                for key, value in grant_data.items():
                                    if value is not None:
                                        setattr(existing_grant, key, value)
                                existing_grant.updated_at = datetime.utcnow()
                                grants_updated += 1
                            else:
                                # Create new grant
                                new_grant = Grant(
                                    source_id=source_id,
                                    grant_key=grant_key,
                                    **grant_data
                                )
                                db_session.add(new_grant)
                                grants_new += 1
                            
                            grants_found += 1
                        
                        db_session.commit()
                        
                    except Exception as e:
                        error_msg = f"Error parsing {url}: {str(e)}"
                        errors.append(error_msg)
                        print(error_msg)
                    
                    # Extract links for further scraping
                    links = self.extract_links(html, url)
                    
                    # Add next page to queue
                    if links['next_page'] and links['next_page'] not in scraped_urls:
                        urls_to_scrape.append(links['next_page'])
                    
                    # Add detail pages to queue (if enabled)
                    if follow_details:
                        for detail_url in links['grant_details']:
                            if detail_url not in scraped_urls:
                                urls_to_scrape.append(detail_url)
                    
                except Exception as e:
                    error_msg = f"Error scraping {url}: {str(e)}"
                    errors.append(error_msg)
                    print(error_msg)
                    print(traceback.format_exc())
            
            # Update source status
            source.last_scraped = datetime.utcnow()
            source.grants_count = db_session.query(Grant).filter_by(source_id=source_id).count()
            
            if errors:
                source.status = 'partial'
                source.error_message = '\n'.join(errors[-5:])  # Keep last 5 errors
            else:
                source.status = 'success'
                source.error_message = None
            
            # Update scrape history
            scrape_history.pages_scraped = pages_scraped
            scrape_history.grants_found = grants_found
            scrape_history.grants_new = grants_new
            scrape_history.grants_updated = grants_updated
            scrape_history.errors = '\n'.join(errors) if errors else None
            scrape_history.duration_seconds = (datetime.utcnow() - start_time).total_seconds()
            scrape_history.status = 'partial' if errors else 'completed'
            
            db_session.add(scrape_history)
            db_session.commit()
            
            return {
                'status': 'success',
                'pages_scraped': pages_scraped,
                'grants_found': grants_found,
                'grants_new': grants_new,
                'grants_updated': grants_updated,
                'errors': errors
            }
            
        except Exception as e:
            db_session.rollback()
            source.status = 'error'
            source.error_message = str(e)
            db_session.commit()
            
            return {
                'status': 'error',
                'message': str(e)
            }
        
        finally:
            db_session.close()
    
    def quick_test(self, url):
        """Quick test of a URL to see if it can be scraped"""
        try:
            # Check robots.txt
            if not self.check_robots_txt(url):
                return {
                    'success': False,
                    'error': 'Blocked by robots.txt'
                }
            
            # Fetch page
            html, cache_id, from_cache = self.fetch_page(url, use_cache=False)
            
            if not html:
                return {
                    'success': False,
                    'error': 'Failed to fetch page'
                }
            
            # Try to parse
            grants = self.llm_parser.parse_html(html, cache_id=cache_id)
            
            return {
                'success': True,
                'grants_found': len(grants),
                'sample': grants[0] if grants else None
            }
            
        except Exception as e:
            return {
                'success': False,
                'error': str(e)
            }