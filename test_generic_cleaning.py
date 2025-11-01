#!/usr/bin/env python3
"""
Test generic HTML cleaning across multiple grant websites
"""
import requests
from llm_parser import LLMParser
from bs4 import BeautifulSoup

# List of grant websites with different structures
# Note: These are actual grant listing/search pages, not foundation homepages
TEST_URLS = [
    {
        'name': 'California Grants Portal',
        'url': 'https://www.grants.ca.gov/?s',
        'expected_indicators': ['grant', 'deadline', 'opportunity']
    },
    {
        'name': 'Florida Grants Portal',
        'url': 'https://www.floridagrants.org/opportunities/',
        'expected_indicators': ['grant', 'deadline', 'opportunity']
    },
    {
        'name': 'Illinois Grants Portal',
        'url': 'https://www.illinoisgrants.org/portal/',
        'expected_indicators': ['grant', 'deadline', 'opportunity']
    },
    {
        'name': 'NYC Council Discretionary Funding',
        'url': 'https://council.nyc.gov/budget/discretionary-funding/',
        'expected_indicators': ['funding', 'grant', 'program']
    },
    {
        'name': 'Community Foundations (Example)',
        'url': 'https://www.cfsv.org/grants-scholarships/grants/',
        'expected_indicators': ['grant', 'funding', 'deadline']
    }
]

def fetch_page(url):
    """Fetch a page with realistic headers"""
    headers = {
        'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/91.0.4472.124 Safari/537.36'
    }
    try:
        response = requests.get(url, headers=headers, timeout=30)
        response.raise_for_status()
        return response.text
    except Exception as e:
        print(f"   ❌ Error fetching: {e}")
        return None

def analyze_html(name, url, html, expected_indicators):
    """Analyze HTML before and after cleaning"""
    parser = LLMParser()

    print(f"\n{'='*80}")
    print(f"Testing: {name}")
    print(f"URL: {url}")
    print(f"{'='*80}")

    # Original HTML stats
    print(f"\n📄 Original HTML:")
    print(f"   Length: {len(html):,} characters")

    # Count indicators in original
    original_counts = {}
    for indicator in expected_indicators:
        count = html.lower().count(indicator.lower())
        if count > 0:
            pos = html.lower().find(indicator.lower())
            original_counts[indicator] = (count, pos)
            print(f"   '{indicator}': {count} occurrences (first at {pos:,})")

    # Clean HTML
    print(f"\n🧹 Cleaned HTML:")
    try:
        clean_html = parser._clean_html(html)
        print(f"   Length: {len(clean_html):,} characters")
        print(f"   Reduction: {100 - (len(clean_html)/len(html)*100):.1f}%")

        # Check what section was extracted
        soup = BeautifulSoup(clean_html, 'html.parser')
        root_tag = soup.find()
        if root_tag:
            tag_info = f"{root_tag.name}"
            if root_tag.get('id'):
                tag_info += f"#{root_tag.get('id')}"
            if root_tag.get('class'):
                tag_info += f".{'.'.join(root_tag.get('class')[:2])}"
            print(f"   Root element: <{tag_info}>")

        # Count indicators in cleaned HTML
        print(f"\n✅ Indicators found in cleaned HTML:")
        cleaned_counts = {}
        for indicator in expected_indicators:
            count = clean_html.lower().count(indicator.lower())
            if count > 0:
                pos = clean_html.lower().find(indicator.lower())
                cleaned_counts[indicator] = (count, pos)
                print(f"   '{indicator}': {count} occurrences (first at {pos:,})")
            else:
                print(f"   ❌ '{indicator}': NOT FOUND")

        # Check if content is within 50k limit
        within_limit = {}
        for indicator in expected_indicators:
            if indicator in cleaned_counts:
                _, pos = cleaned_counts[indicator]
                within_limit[indicator] = pos < 50000

        if within_limit:
            all_within = all(within_limit.values())
            print(f"\n📏 Within 50k character limit:")
            for indicator, is_within in within_limit.items():
                status = "✅" if is_within else "❌"
                print(f"   {status} '{indicator}': {is_within}")

            if all_within:
                print(f"\n🎉 SUCCESS: All indicators within first 50k chars!")
            else:
                print(f"\n⚠️  PROBLEM: Some indicators beyond 50k char limit")

        # Show preview
        print(f"\n📝 First 500 characters of cleaned HTML:")
        print("-" * 80)
        print(clean_html[:500])
        print("-" * 80)

        return {
            'success': True,
            'original_length': len(html),
            'cleaned_length': len(clean_html),
            'reduction_percent': 100 - (len(clean_html)/len(html)*100),
            'indicators_found': len(cleaned_counts),
            'all_within_50k': all(within_limit.values()) if within_limit else False
        }

    except Exception as e:
        print(f"   ❌ Error cleaning HTML: {e}")
        import traceback
        traceback.print_exc()
        return {'success': False, 'error': str(e)}

def main():
    print("="*80)
    print("GENERIC HTML CLEANING TEST")
    print("Testing across multiple grant websites with different structures")
    print("="*80)

    results = []

    for site in TEST_URLS:
        print(f"\n\nFetching {site['name']}...")
        html = fetch_page(site['url'])

        if html:
            result = analyze_html(
                site['name'],
                site['url'],
                html,
                site['expected_indicators']
            )
            result['name'] = site['name']
            result['url'] = site['url']
            results.append(result)
        else:
            results.append({
                'name': site['name'],
                'url': site['url'],
                'success': False,
                'error': 'Failed to fetch'
            })

    # Summary
    print("\n\n" + "="*80)
    print("SUMMARY")
    print("="*80)

    successful = [r for r in results if r.get('success')]
    print(f"\nSuccessfully processed: {len(successful)}/{len(results)} sites")

    if successful:
        avg_reduction = sum(r['reduction_percent'] for r in successful) / len(successful)
        print(f"Average HTML reduction: {avg_reduction:.1f}%")

        sites_within_50k = [r for r in successful if r.get('all_within_50k')]
        print(f"\nSites with all indicators within 50k: {len(sites_within_50k)}/{len(successful)}")

        for r in results:
            status = "✅" if r.get('all_within_50k') else "❌" if r.get('success') else "⚠️"
            print(f"{status} {r['name']}")

if __name__ == '__main__':
    main()
