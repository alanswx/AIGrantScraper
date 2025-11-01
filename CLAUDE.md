# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## System Overview

This is a grant scraping system for nonprofits that combines web scraping with LLM-powered parsing. The system scrapes grant websites, caches the HTML, uses LMStudio to parse grant information, and provides a web interface for management and viewing.

## Core Architecture

### Data Flow
1. **Sources** → **Scraper** → **Cache Manager** → **LLM Parser** → **Database**
2. Web interface manages sources and displays parsed grants
3. Prompt debugging interface allows testing/refining LLM prompts with cached HTML

### Key Components
- `scraper.py`: Web scraping engine with robots.txt compliance and pagination following
- `llm_parser.py`: LMStudio integration for intelligent HTML parsing 
- `cache_manager.py`: HTML caching system (1 week default)
- `models.py`: SQLAlchemy ORM with 6 tables (sources, grants, scrape_history, cached_pages, prompts, parsing_results)
- `app.py`: Flask web application with 4 main interfaces
- `config.py`: Centralized configuration

### Database Design
- **Grant deduplication**: Uses SHA256 hash of (title + organization + url) as `grant_key`
- **Prompt versioning**: Supports default prompts and source-specific overrides
- **Scraping tracking**: Full history with pages scraped, grants found, errors
- **Cache metadata**: Tracks expiration, JavaScript requirements, status codes

## Essential Commands

### Setup and Running
```bash
# Install dependencies
pip install -r requirements.txt

# Start LMStudio (required external dependency)
# Load lfm2-8b-a1b model on localhost:1234

# Run the application
python app.py
# Access at http://localhost:5000
```

### Development Commands
```bash
# Initialize database (automatic on first run)
python -c "from models import init_db; init_db()"

# Clear expired cache
python -c "from cache_manager import CacheManager; CacheManager().clear_expired()"

# Test LMStudio connection
curl http://localhost:1234/v1/models
```

## Configuration

Edit `config.py` for:
- **LMStudio settings**: URL, model name, timeout
- **Cache timeout**: Default 7 days
- **Scraper behavior**: Rate limiting, user agent, request timeout
- **Database paths**: SQLite file location

## LMStudio Integration

**Critical dependency**: Requires LMStudio running on localhost:1234 with lfm2-8b-a1b model loaded.

The system sends HTML content to LMStudio with structured prompts expecting JSON responses with specific grant fields (title, organization, deadline, amounts, etc.). The prompt debugging interface at `/debug-prompt` is essential for testing and refining prompts for different grant websites.

## Web Interface Routes

- `/`: Dashboard with grant listing, filtering, pagination
- `/sources`: Source management, scraping controls, status monitoring  
- `/debug-prompt`: Prompt testing with cached HTML
- `/grant/<id>`: Individual grant details
- `/export/csv`: CSV export with current filters

## Testing and Debugging

**Prompt Debugging Workflow**:
1. Scrape a source to cache HTML
2. Use `/debug-prompt` to select cached page
3. Test/refine prompts against actual HTML
4. Save working prompts for reuse

**Source Testing**: Use "Test" button on sources page for quick validation before full scraping.

## Key Limitations

- **JavaScript sites**: Detected but not rendered (marked in status)
- **Robots.txt compliance**: Sites blocking the user agent cannot be scraped
- **LMStudio dependency**: System unusable without LMStudio running
- **Single-threaded scraping**: One source at a time to respect rate limits