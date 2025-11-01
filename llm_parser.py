import requests
import json
import re
from datetime import datetime
from dateutil import parser as date_parser
from bs4 import BeautifulSoup, Comment
from config import Config
from models import Prompt, ParsingResult, get_session

class LLMParser:
    def __init__(self):
        self.api_url = Config.LMSTUDIO_URL
        self.model = Config.LMSTUDIO_MODEL
        self.timeout = Config.LMSTUDIO_TIMEOUT
    
    def get_prompt(self, source_id=None):
        """Get the appropriate prompt for a source"""
        session = get_session()
        try:
            # Check for source-specific prompt
            if source_id:
                source_prompt = session.query(Prompt).filter_by(
                    source_id=source_id, is_active=True
                ).order_by(Prompt.version.desc()).first()
                if source_prompt:
                    return source_prompt
            
            # Fall back to default prompt
            default_prompt = session.query(Prompt).filter_by(
                is_default=True, is_active=True
            ).first()
            
            return default_prompt
        finally:
            session.close()
    
    def parse_html(self, html_content, source_id=None, prompt_override=None, cache_id=None):
        """Parse HTML content using LMStudio"""
        if prompt_override:
            prompt_template = prompt_override
            prompt_id = None
        else:
            prompt_obj = self.get_prompt(source_id)
            if not prompt_obj:
                raise ValueError("No prompt template available")
            prompt_template = prompt_obj.prompt_template
            prompt_id = prompt_obj.id
        
        # Clean HTML for better parsing
        clean_html = self._clean_html(html_content)
        
        # Format the prompt
        prompt = prompt_template.replace('{html_content}', clean_html[:50000])  # Limit HTML size
        
        try:
            # Call LMStudio API
            response = requests.post(
                self.api_url,
                json={
                    "model": self.model,
                    "messages": [
                        {
                            "role": "system",
                            "content": "You are a helpful assistant that extracts structured grant information from HTML. Always return valid JSON."
                        },
                        {
                            "role": "user",
                            "content": prompt
                        }
                    ],
                    "temperature": 0.1,
                    "max_tokens": 8000,  # Increased to allow for complete JSON output with many grants
                    "stream": False
                },
                timeout=self.timeout
            )
            
            response.raise_for_status()
            result = response.json()
            
            # Extract the response content
            raw_output = result['choices'][0]['message']['content']
            
            # Parse JSON from response
            parsed_data = self._extract_json(raw_output)
            
            # Save parsing result if we have a cache_id
            if cache_id and prompt_id:
                self._save_parsing_result(cache_id, prompt_id, raw_output, parsed_data, True)
            
            # Process and normalize the data
            if isinstance(parsed_data, list):
                return [self._normalize_grant(grant) for grant in parsed_data]
            else:
                return [self._normalize_grant(parsed_data)]
                
        except requests.exceptions.RequestException as e:
            error_msg = f"LMStudio API error: {str(e)}"
            if cache_id and prompt_id:
                self._save_parsing_result(cache_id, prompt_id, "", None, False, error_msg)
            raise Exception(error_msg)
        except Exception as e:
            error_msg = f"Parsing error: {str(e)}"
            if cache_id and prompt_id:
                self._save_parsing_result(cache_id, prompt_id, raw_output if 'raw_output' in locals() else "", None, False, error_msg)
            raise Exception(error_msg)
    
    def _clean_html(self, html_content):
        """Clean HTML content and extract main content areas intelligently"""
        try:
            soup = BeautifulSoup(html_content, 'html.parser')

            # Remove boilerplate elements
            for element in soup.find_all(['script', 'style', 'nav', 'header', 'footer', 'aside']):
                element.decompose()

            # Remove HTML comments
            for comment in soup.find_all(string=lambda text: isinstance(text, Comment)):
                comment.extract()

            # Try to find main content area (prioritized order)
            main_content = None

            # 1. Look for grant/result-specific sections first (highest priority)
            for identifier in ['grants-list', 'grant-list', 'results', 'search-results']:
                # Try class first
                elements = soup.find_all(class_=lambda x: x and identifier in str(x).lower())
                if elements:
                    # Find the one with most content
                    main_content = max(elements, key=lambda el: len(el.get_text(strip=True)))
                    break
                # Try id
                elements = soup.find_all(id=lambda x: x and identifier in str(x).lower())
                if elements:
                    main_content = max(elements, key=lambda el: len(el.get_text(strip=True)))
                    break

            # 2. Look for <article> tags
            if not main_content:
                articles = soup.find_all('article')
                if articles:
                    # If multiple articles, wrap them
                    main_content = soup.new_tag('div')
                    for article in articles:
                        main_content.append(article)

            # 3. Look for elements with role="main" or role="search"
            if not main_content:
                main_content = soup.find(attrs={'role': ['main', 'search']})

            # 4. Look for <main> tag
            if not main_content:
                main_content = soup.find('main')

            # 5. Look for divs with class/id containing 'content'
            if not main_content:
                for identifier in ['content', 'main']:
                    # Try class first
                    elements = soup.find_all(class_=lambda x: x and identifier in str(x).lower())
                    if elements:
                        # Find the one with most content
                        main_content = max(elements, key=lambda el: len(el.get_text(strip=True)))
                        break
                    # Try id
                    elements = soup.find_all(id=lambda x: x and identifier in str(x).lower())
                    if elements:
                        main_content = max(elements, key=lambda el: len(el.get_text(strip=True)))
                        break

            # 5. Detect repeated structural patterns (grant cards)
            if not main_content:
                # Look for parent elements containing multiple children with similar structure
                potential_containers = []

                for container in soup.find_all(['div', 'section', 'ul']):
                    children = [child for child in container.find_all(recursive=False)
                               if child.name and len(child.get_text(strip=True)) > 50]

                    # If container has 5+ similar children, likely a listing
                    if len(children) >= 5:
                        # Check if children have similar class patterns
                        if children[0].get('class'):
                            similar_count = sum(1 for child in children[1:]
                                              if child.get('class') == children[0].get('class'))
                            if similar_count >= 4:  # At least 5 similar items
                                potential_containers.append((container, len(children)))

                if potential_containers:
                    # Use the container with the most children
                    main_content = max(potential_containers, key=lambda x: x[1])[0]

            # 6. Fall back to body or entire document
            if not main_content:
                main_content = soup.find('body') or soup

            # Convert back to string and clean up whitespace
            html_str = str(main_content)
            html_str = re.sub(r'\s+', ' ', html_str)

            return html_str.strip()

        except Exception as e:
            # If parsing fails, fall back to basic regex cleaning
            html_content = re.sub(r'<script[^>]*>.*?</script>', '', html_content, flags=re.DOTALL | re.IGNORECASE)
            html_content = re.sub(r'<style[^>]*>.*?</style>', '', html_content, flags=re.DOTALL | re.IGNORECASE)
            html_content = re.sub(r'\s+', ' ', html_content)
            html_content = re.sub(r'<!--.*?-->', '', html_content, flags=re.DOTALL)
            return html_content.strip()
    
    def _extract_json(self, text):
        """Extract JSON from LLM response"""
        # Strip markdown code blocks (```json ... ``` or ``` ... ```)
        text = re.sub(r'```(?:json)?\s*', '', text)
        text = text.strip()

        # Try to find JSON in the response
        json_match = re.search(r'(\{.*\}|\[.*\])', text, re.DOTALL)
        if json_match:
            try:
                return json.loads(json_match.group(1))
            except json.JSONDecodeError:
                pass

        # Try parsing the entire response as JSON
        try:
            return json.loads(text)
        except json.JSONDecodeError:
            # Try to fix common JSON issues
            text = text.strip()
            text = re.sub(r',\s*}', '}', text)  # Remove trailing commas
            text = re.sub(r',\s*]', ']', text)  # Remove trailing commas

            try:
                return json.loads(text)
            except json.JSONDecodeError as e:
                raise ValueError(f"Could not parse JSON from response: {e}")
    
    def _normalize_grant(self, grant_data):
        """Normalize grant data fields"""
        if not grant_data:
            return None

        # Helper function to convert dict/list to string
        def to_string(value):
            if isinstance(value, (dict, list)):
                return json.dumps(value)
            return str(value) if value else ''

        # Handle alternative field names from LLM
        organization = grant_data.get('organization') or grant_data.get('agency') or grant_data.get('organization_name') or ''
        url = grant_data.get('url') or grant_data.get('link') or grant_data.get('application_url') or ''
        description = grant_data.get('description') or grant_data.get('purpose') or grant_data.get('summary') or ''
        focus_areas = grant_data.get('focus_areas') or grant_data.get('categories') or ''
        eligibility = grant_data.get('eligibility') or grant_data.get('eligible_applicants') or ''

        normalized = {
            'title': grant_data.get('title', ''),
            'organization': organization,
            'url': url,
            'amount_text': grant_data.get('amount_text', ''),
            'eligibility': to_string(eligibility),
            'requirements': to_string(grant_data.get('requirements', '')),
            'application_process': to_string(grant_data.get('application_process', '')),
            'contact_info': to_string(grant_data.get('contact_info', '')),
            'geographic_restrictions': to_string(grant_data.get('geographic_restrictions', '')),
            'focus_areas': to_string(focus_areas),
            'description': description,
            'raw_data': grant_data
        }
        
        # Parse deadline
        deadline_str = grant_data.get('deadline')
        if deadline_str:
            try:
                normalized['deadline'] = date_parser.parse(deadline_str)
            except:
                normalized['deadline'] = None
        else:
            normalized['deadline'] = None
        
        # Parse open date
        open_date_str = grant_data.get('open_date')
        if open_date_str:
            try:
                normalized['open_date'] = date_parser.parse(open_date_str)
            except:
                normalized['open_date'] = None
        else:
            normalized['open_date'] = None
        
        # Parse amounts - handle various LLM response formats
        amount_min = grant_data.get('amount_min')
        amount_max = grant_data.get('amount_max')

        # Check for nested funding structure
        if not amount_min and not amount_max:
            funding = grant_data.get('total_estimated_funding') or grant_data.get('funding') or grant_data.get('award_range')
            if isinstance(funding, dict):
                amount_min = funding.get('low') or funding.get('min') or funding.get('minimum')
                amount_max = funding.get('high') or funding.get('max') or funding.get('maximum')

        normalized['amount_min'] = self._parse_amount(amount_min)
        normalized['amount_max'] = self._parse_amount(amount_max)

        # If amounts weren't provided separately, try to parse from amount_text
        if not normalized['amount_min'] and not normalized['amount_max'] and normalized['amount_text']:
            min_amt, max_amt = self._parse_amount_range(normalized['amount_text'])
            normalized['amount_min'] = min_amt
            normalized['amount_max'] = max_amt
        
        return normalized
    
    def _parse_amount(self, amount):
        """Parse amount string to float"""
        if not amount:
            return None
        
        if isinstance(amount, (int, float)):
            return float(amount)
        
        # Remove currency symbols and commas
        amount_str = str(amount)
        amount_str = re.sub(r'[$,€£¥]', '', amount_str)
        amount_str = amount_str.strip()
        
        # Handle "k" notation (e.g., "50k" = 50000)
        if amount_str.lower().endswith('k'):
            try:
                return float(amount_str[:-1]) * 1000
            except:
                pass
        
        # Handle "m" notation (e.g., "1.5m" = 1500000)
        if amount_str.lower().endswith('m'):
            try:
                return float(amount_str[:-1]) * 1000000
            except:
                pass
        
        try:
            return float(amount_str)
        except:
            return None
    
    def _parse_amount_range(self, text):
        """Extract min and max amounts from text"""
        if not text:
            return None, None
        
        # Look for ranges like "$5,000 - $10,000" or "$5k-10k"
        range_pattern = r'[$€£¥]?\s*([0-9,]+\.?[0-9]*[km]?)\s*[-–—to]\s*[$€£¥]?\s*([0-9,]+\.?[0-9]*[km]?)'
        match = re.search(range_pattern, text, re.IGNORECASE)
        
        if match:
            min_val = self._parse_amount(match.group(1))
            max_val = self._parse_amount(match.group(2))
            return min_val, max_val
        
        # Look for "up to" patterns
        up_to_pattern = r'up\s+to\s+[$€£¥]?\s*([0-9,]+\.?[0-9]*[km]?)'
        match = re.search(up_to_pattern, text, re.IGNORECASE)
        
        if match:
            max_val = self._parse_amount(match.group(1))
            return None, max_val
        
        # Look for single amounts
        single_pattern = r'[$€£¥]\s*([0-9,]+\.?[0-9]*[km]?)'
        match = re.search(single_pattern, text)
        
        if match:
            val = self._parse_amount(match.group(1))
            return val, val
        
        return None, None
    
    def _save_parsing_result(self, cache_id, prompt_id, raw_output, parsed_data, success, error_msg=None):
        """Save parsing result to database"""
        session = get_session()
        try:
            result = ParsingResult(
                cached_page_id=cache_id,
                prompt_id=prompt_id,
                raw_output=raw_output,
                parsed_data=parsed_data,
                success=success,
                error_message=error_msg
            )
            session.add(result)
            session.commit()
        finally:
            session.close()