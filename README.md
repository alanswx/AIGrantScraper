# Grant Scraper

A web scraping system for nonprofit grants that uses LMStudio for intelligent parsing of grant information from websites.

## Features

- **Web Scraping**: Automatically scrapes grant websites with pagination and detail page following
- **Intelligent Parsing**: Uses LMStudio AI to extract structured grant information from HTML
- **Caching System**: Caches scraped pages for 1 week (configurable) to avoid redundant requests
- **Robots.txt Compliance**: Respects robots.txt files
- **Web Dashboard**: User-friendly interface for managing sources and viewing grants
- **Prompt Debugging**: Test and refine LLM prompts with cached HTML
- **CSV Export**: Export grants to CSV format for further analysis
- **Deduplication**: Automatically detects and merges duplicate grants

## Prerequisites

1. **Python 3.8+**
2. **LMStudio** running on `localhost:1234` with the `lfm2-8b-a1b` model loaded
3. **SQLite** (included with Python)

## Installation

1. Clone or download the grant_scraper directory

2. Install Python dependencies:
```bash
cd grant_scraper
pip install -r requirements.txt
```

3. Ensure LMStudio is running:
   - Start LMStudio
   - Load the `lfm2-8b-a1b` model (or update the model name in `config.py`)
   - Make sure the server is running on `http://localhost:1234`

## Running the Application

1. Start the Flask application:
```bash
python app.py
```

2. Open your browser and navigate to:
```
http://localhost:5000
```

## Usage Guide

### Adding Grant Sources

1. Go to the **Sources** page
2. Enter a name and URL for the grant source
3. Click **Add Source**
4. Use the **Test** button to quickly verify the source can be scraped
5. Click **Scrape** to start the full scraping process

### Viewing Grants

1. The **Dashboard** shows all scraped grants
2. Use filters to:
   - Search by keyword
   - Filter by source
   - View upcoming deadlines
3. Click on a grant title for full details
4. Use **Export CSV** to download filtered results

### Debugging Prompts

1. Go to **Debug Prompts** page
2. Select a cached HTML page
3. Edit or create a new prompt template
4. Test the prompt to see parsed results
5. Save successful prompts for reuse

### Prompt Template Variables

The default prompt template uses these fields:
- `title`: Grant title
- `organization`: Offering organization
- `deadline`: Application deadline (YYYY-MM-DD)
- `open_date`: When applications open
- `amount_min/max`: Grant amount range
- `amount_text`: Original amount text
- `url`: Application URL
- `eligibility`: Who can apply
- `requirements`: Application requirements
- `application_process`: How to apply
- `contact_info`: Contact details
- `geographic_restrictions`: Location requirements
- `focus_areas`: Grant categories
- `description`: Brief description

## Configuration

Edit `config.py` to customize:

- `CACHE_TIMEOUT_DAYS`: How long to cache pages (default: 7)
- `LMSTUDIO_URL`: LMStudio API endpoint
- `LMSTUDIO_MODEL`: Model name to use
- `DELAY_BETWEEN_REQUESTS`: Rate limiting delay
- `GRANTS_PER_PAGE`: Pagination size

## Database Schema

The system uses SQLite with these main tables:
- `sources`: Grant source websites
- `grants`: Individual grant records
- `scrape_history`: Scraping logs
- `cached_pages`: HTML cache metadata
- `prompts`: LLM prompt templates
- `parsing_results`: Debug/testing results

## Troubleshooting

### LMStudio Connection Issues
- Verify LMStudio is running on port 1234
- Check the model is loaded
- Test with: `curl http://localhost:1234/v1/models`

### Scraping Failures
- Check if the site requires JavaScript (marked in status)
- Verify robots.txt isn't blocking access
- Use the Test button to debug individual sources

### Parsing Issues
- Use the Debug Prompts interface to refine prompts
- Check if the HTML structure matches expected format
- Consider creating source-specific prompts

## Tips for Best Results

1. **Start URLs**: Use pages that list multiple grants, not individual grant pages
2. **Test First**: Always use the Test button before full scraping
3. **Monitor Status**: Check the Sources page for scraping progress
4. **Refine Prompts**: Use the debug interface to improve parsing accuracy
5. **Regular Updates**: Re-scrape sources weekly for new grants

## Future Enhancements

Potential improvements to consider:
- JavaScript rendering support (Selenium/Playwright)
- Scheduled/automated scraping
- Email notifications for new grants
- Advanced filtering and saved searches
- Grant application deadline reminders
- Multi-user support with authentication
- More sophisticated duplicate detection
- Grant eligibility matching

## License

This project is provided as-is for educational and nonprofit use.