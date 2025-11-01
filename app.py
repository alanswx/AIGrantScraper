from flask import Flask, render_template, request, jsonify, redirect, url_for, send_file
import pandas as pd
from datetime import datetime
import io
import threading
from config import Config
from models import init_db, get_session, Source, Grant, ScrapeHistory, Prompt, CachedPage, ParsingResult
from scraper import GrantScraper
from cache_manager import CacheManager
from llm_parser import LLMParser

app = Flask(__name__)
app.config.from_object(Config)

# Initialize database
init_db()

# Initialize components
scraper = GrantScraper()
cache_manager = CacheManager()
llm_parser = LLMParser()

# In-memory storage for test results
test_results = {}

@app.route('/')
def dashboard():
    """Main dashboard showing grants"""
    session = get_session()
    try:
        page = request.args.get('page', 1, type=int)
        per_page = Config.GRANTS_PER_PAGE
        
        # Get filter parameters
        source_id = request.args.get('source_id', type=int)
        search_query = request.args.get('q', '')
        
        # Build query
        query = session.query(Grant)
        
        if source_id:
            query = query.filter_by(source_id=source_id)
        
        if search_query:
            search_pattern = f'%{search_query}%'
            query = query.filter(
                (Grant.title.like(search_pattern)) |
                (Grant.organization.like(search_pattern)) |
                (Grant.description.like(search_pattern))
            )
        
        # Order by deadline (upcoming first)
        query = query.order_by(Grant.deadline.asc().nullslast(), Grant.created_at.desc())
        
        # Paginate
        total = query.count()
        grants = query.offset((page - 1) * per_page).limit(per_page).all()
        
        # Get sources for filter dropdown
        sources = session.query(Source).order_by(Source.name).all()
        
        return render_template('dashboard.html',
            grants=grants,
            sources=sources,
            page=page,
            total=total,
            per_page=per_page,
            source_id=source_id,
            search_query=search_query,
            now=datetime.utcnow()
        )
    finally:
        session.close()

@app.route('/sources')
def sources():
    """Manage grant sources"""
    session = get_session()
    try:
        sources = session.query(Source).order_by(Source.name).all()
        
        # Get recent scrape history for each source
        for source in sources:
            source.recent_history = session.query(ScrapeHistory).filter_by(
                source_id=source.id
            ).order_by(ScrapeHistory.timestamp.desc()).first()
        
        return render_template('sources.html', sources=sources)
    finally:
        session.close()

@app.route('/sources/add', methods=['POST'])
def add_source():
    """Add a new grant source"""
    session = get_session()
    try:
        url = request.form.get('url', '').strip()
        name = request.form.get('name', '').strip()
        
        if not url or not name:
            return jsonify({'error': 'URL and name are required'}), 400
        
        # Check if source already exists
        existing = session.query(Source).filter_by(url=url).first()
        if existing:
            return jsonify({'error': 'Source already exists'}), 400
        
        # Create new source
        source = Source(url=url, name=name)
        session.add(source)
        session.commit()
        
        return jsonify({
            'success': True,
            'id': source.id,
            'message': 'Source added successfully'
        })
    finally:
        session.close()

@app.route('/sources/<int:source_id>/delete', methods=['POST'])
def delete_source(source_id):
    """Delete a grant source and all its grants"""
    session = get_session()
    try:
        source = session.query(Source).filter_by(id=source_id).first()

        if not source:
            return jsonify({'error': 'Source not found'}), 404

        # Delete the source (cascade will delete related grants and history)
        session.delete(source)
        session.commit()

        return jsonify({
            'success': True,
            'message': 'Source deleted successfully'
        })
    finally:
        session.close()

@app.route('/sources/<int:source_id>/scrape', methods=['POST'])
def scrape_source(source_id):
    """Start scraping a source"""
    def run_scrape():
        result = scraper.scrape_source(source_id)
        print(f"Scraping completed for source {source_id}: {result}")
    
    # Start scraping in background
    thread = threading.Thread(target=run_scrape)
    thread.daemon = True
    thread.start()
    
    return jsonify({
        'success': True,
        'message': 'Scraping started in background'
    })

@app.route('/sources/<int:source_id>/test', methods=['POST'])
def test_source(source_id):
    """Test scraping a source (runs in background)"""
    session = get_session()
    try:
        source = session.query(Source).get(source_id)
        if not source:
            return jsonify({'error': 'Source not found'}), 404

        # Set initial status
        test_results[source_id] = {'status': 'running', 'result': None}

        def run_test():
            try:
                result = scraper.quick_test(source.url)
                test_results[source_id] = {'status': 'completed', 'result': result}
            except Exception as e:
                test_results[source_id] = {
                    'status': 'error',
                    'result': {'success': False, 'error': str(e)}
                }

        # Start test in background
        thread = threading.Thread(target=run_test)
        thread.daemon = True
        thread.start()

        return jsonify({
            'success': True,
            'message': 'Test started in background'
        })
    finally:
        session.close()

@app.route('/sources/<int:source_id>/test/status', methods=['GET'])
def test_status(source_id):
    """Check status of background test"""
    if source_id not in test_results:
        return jsonify({'status': 'not_found'}), 404

    return jsonify(test_results[source_id])

@app.route('/debug-prompt')
def debug_prompt():
    """Prompt debugging interface"""
    session = get_session()
    try:
        # Get cached pages
        cached_pages = cache_manager.get_all_cached()
        
        # Get prompts
        prompts = session.query(Prompt).order_by(Prompt.name).all()
        
        return render_template('debug_prompt.html',
            cached_pages=cached_pages,
            prompts=prompts
        )
    finally:
        session.close()

@app.route('/debug-prompt/html/<int:cache_id>', methods=['GET'])
def get_cached_html(cache_id):
    """Get cached HTML for preview"""
    try:
        cached = cache_manager.get_by_id(cache_id)
        if not cached:
            return jsonify({'error': 'Cached page not found'}), 404

        return jsonify({
            'success': True,
            'html': cached['html'],
            'url': cached['url']
        })
    except Exception as e:
        return jsonify({'error': str(e)}), 500

@app.route('/debug-prompt/test', methods=['POST'])
def test_prompt():
    """Test a prompt with cached HTML"""
    try:
        cache_id = request.json.get('cache_id')
        prompt_text = request.json.get('prompt')
        
        # Get cached HTML
        cached = cache_manager.get_by_id(cache_id)
        if not cached:
            return jsonify({'error': 'Cached page not found'}), 404
        
        # Parse with custom prompt
        try:
            results = llm_parser.parse_html(
                cached['html'],
                prompt_override=prompt_text,
                cache_id=cache_id
            )
            
            return jsonify({
                'success': True,
                'results': results,
                'count': len(results)
            })
        except Exception as e:
            return jsonify({
                'success': False,
                'error': str(e)
            })
    except Exception as e:
        return jsonify({'error': str(e)}), 500

@app.route('/prompts/save', methods=['POST'])
def save_prompt():
    """Save a new prompt"""
    session = get_session()
    try:
        name = request.json.get('name')
        prompt_text = request.json.get('prompt')
        source_id = request.json.get('source_id')
        is_default = request.json.get('is_default', False)
        
        # Create new prompt
        prompt = Prompt(
            name=name,
            prompt_template=prompt_text,
            source_id=source_id if source_id else None,
            is_default=is_default
        )
        
        # If setting as default, unset other defaults
        if is_default:
            session.query(Prompt).update({'is_default': False})
        
        session.add(prompt)
        session.commit()
        
        return jsonify({
            'success': True,
            'id': prompt.id,
            'message': 'Prompt saved successfully'
        })
    finally:
        session.close()

@app.route('/export/csv')
def export_csv():
    """Export grants to CSV"""
    session = get_session()
    try:
        # Get filter parameters (same as dashboard)
        source_id = request.args.get('source_id', type=int)
        search_query = request.args.get('q', '')
        
        # Build query
        query = session.query(Grant).join(Source)
        
        if source_id:
            query = query.filter(Grant.source_id == source_id)
        
        if search_query:
            search_pattern = f'%{search_query}%'
            query = query.filter(
                (Grant.title.like(search_pattern)) |
                (Grant.organization.like(search_pattern)) |
                (Grant.description.like(search_pattern))
            )
        
        grants = query.all()
        
        # Convert to DataFrame
        data = []
        for grant in grants:
            data.append({
                'Title': grant.title,
                'Organization': grant.organization,
                'Source': grant.source.name,
                'Deadline': grant.deadline.strftime('%Y-%m-%d') if grant.deadline else '',
                'Open Date': grant.open_date.strftime('%Y-%m-%d') if grant.open_date else '',
                'Min Amount': grant.amount_min,
                'Max Amount': grant.amount_max,
                'Amount Text': grant.amount_text,
                'URL': grant.url,
                'Eligibility': grant.eligibility,
                'Requirements': grant.requirements,
                'Application Process': grant.application_process,
                'Contact': grant.contact_info,
                'Geographic Restrictions': grant.geographic_restrictions,
                'Focus Areas': grant.focus_areas,
                'Description': grant.description
            })
        
        df = pd.DataFrame(data)
        
        # Create CSV
        output = io.BytesIO()
        df.to_csv(output, index=False)
        output.seek(0)
        
        return send_file(
            io.BytesIO(output.read()),
            mimetype='text/csv',
            as_attachment=True,
            download_name=f'grants_export_{datetime.now().strftime("%Y%m%d_%H%M%S")}.csv'
        )
    finally:
        session.close()

@app.route('/grant/<int:grant_id>')
def grant_detail(grant_id):
    """View grant details"""
    session = get_session()
    try:
        grant = session.query(Grant).get(grant_id)
        if not grant:
            return "Grant not found", 404
        
        return render_template('grant_detail.html', grant=grant, now=datetime.utcnow())
    finally:
        session.close()

@app.route('/cache/clear-expired', methods=['POST'])
def clear_expired_cache():
    """Clear expired cache entries"""
    count = cache_manager.clear_expired()
    return jsonify({
        'success': True,
        'message': f'Cleared {count} expired cache entries'
    })

if __name__ == '__main__':
    app.run(debug=Config.DEBUG, host='0.0.0.0', port=8080)