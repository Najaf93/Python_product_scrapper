#!/usr/bin/env python3
"""
Aashirvaad Products Scraper

Collects all Aashirvaad product names and primary image URLs from https://aashirvaad.com/
and writes them to a JSON file.
"""

import argparse
import json
import logging
import random
import re
import time
import urllib.parse
import urllib.robotparser
from pathlib import Path
from typing import Dict, List, Optional, Set

import requests
from bs4 import BeautifulSoup
from tenacity import retry, stop_after_attempt, wait_exponential, retry_if_exception_type


# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)


class AashirvaadScraper:
    def __init__(self, base_url: str = "https://aashirvaad.com"):
        self.base_url = base_url
        self.domain = urllib.parse.urlparse(base_url).netloc
        self.session = requests.Session()
        self.session.headers.update({
            'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/91.0.4472.124 Safari/537.36',
            'Accept': 'text/html,application/xhtml+xml,application/xml;q=0.9,image/webp,*/*;q=0.8',
            'Accept-Language': 'en-US,en;q=0.5',
            'Accept-Encoding': 'gzip, deflate',
            'Connection': 'keep-alive',
            'Upgrade-Insecure-Requests': '1',
        })
        self.robots_parser = urllib.robotparser.RobotFileParser()
        self.robots_parser.set_url(f"{base_url}/robots.txt")
        self.visited_urls: Set[str] = set()
        self.product_urls: Set[str] = set()
        self.scraped_products: List[Dict] = []
        
        # Load robots.txt
        try:
            # Test if robots.txt is accessible
            test_response = self.session.get(f"{base_url}/robots.txt", timeout=10)
            if test_response.status_code == 200:
                self.robots_parser.read()
                logger.info("Robots.txt loaded successfully")
            else:
                logger.warning(f"Robots.txt returned status {test_response.status_code}, proceeding without restrictions")
                self.robots_parser.allow_all = True
        except Exception as e:
            logger.warning(f"Could not load robots.txt: {e}")
            # Continue without robots.txt restrictions for educational purposes
            self.robots_parser.allow_all = True
    
    def _is_allowed_by_robots(self, url: str) -> bool:
        """Check if URL is allowed by robots.txt"""
        # If robots.txt couldn't be loaded or allows all, return True
        if getattr(self.robots_parser, 'allow_all', False):
            return True
        
        # If robots.txt has no entries (parsing issue), be permissive
        if not hasattr(self.robots_parser, 'entries') or not self.robots_parser.entries:
            logger.debug("No robots.txt entries found, allowing access")
            return True
        
        result = self.robots_parser.can_fetch('*', url)
        logger.debug(f"robots.txt check for {url}: {result}")
        return result
    
    def _make_request(self, url: str) -> Optional[requests.Response]:
        """Make HTTP request with retry logic"""
        if not self._is_allowed_by_robots(url):
            logger.warning(f"URL disallowed by robots.txt: {url}")
            return None
        
        @retry(
            stop=stop_after_attempt(3),
            wait=wait_exponential(multiplier=1, min=4, max=10),
            retry=retry_if_exception_type((requests.exceptions.RequestException, requests.exceptions.Timeout))
        )
        def _request():
            response = self.session.get(url, timeout=30)
            response.raise_for_status()
            return response
        
        try:
            return _request()
        except Exception as e:
            logger.error(f"Failed to fetch {url} after retries: {e}")
            return None
    
    def _get_absolute_url(self, url: str, base_url: str = None) -> str:
        """Convert relative URL to absolute URL"""
        if url.startswith(('http://', 'https://')):
            return url
        base = base_url or self.base_url
        return urllib.parse.urljoin(base, url)
    
    def _is_internal_link(self, url: str) -> bool:
        """Check if URL belongs to the target domain"""
        parsed = urllib.parse.urlparse(url)
        return parsed.netloc == self.domain or parsed.netloc == ''
    
    def _is_product_listing_page(self, url: str) -> bool:
        """Check if URL is likely a product listing page"""
        return any(keyword in url.lower() for keyword in ['/product', '/products', '/category'])
    
    def _is_product_detail_page(self, url: str) -> bool:
        """Check if URL is likely a product detail page"""
        # Product detail pages usually have specific patterns
        path = urllib.parse.urlparse(url).path.lower()
        # Look for patterns like /our-products/category/product-name.html
        return bool(re.search(r'/our-products/[^/]+/[^/]+\.html$', path))
    
    def _crawl_with_delay(self):
        """Add polite delay between requests"""
        delay = 1.0 + random.uniform(0, 0.5)  # 1-1.5 seconds with jitter
        time.sleep(delay)
    
    def discover_product_urls(self, start_url: str = None) -> Set[str]:
        """Discover product URLs by crawling the site"""
        start_url = start_url or self.base_url
        queue = [start_url]
        
        logger.info(f"Starting URL discovery from {start_url}")
        
        while queue:
            url = queue.pop(0)
            if url in self.visited_urls:
                continue
            
            self.visited_urls.add(url)
            logger.info(f"Crawling: {url}")
            
            response = self._make_request(url)
            if not response:
                continue
            
            try:
                soup = BeautifulSoup(response.content, 'lxml')
                
                # Extract all links
                for link in soup.find_all('a', href=True):
                    href = link['href'].strip()
                    if not href or href.startswith(('#', 'javascript:', 'mailto:', 'tel:')):
                        continue
                    
                    absolute_url = self._get_absolute_url(href, url)
                    
                    if not self._is_internal_link(absolute_url):
                        continue
                    
                    # Check if it's a product detail page
                    if self._is_product_detail_page(absolute_url):
                        self.product_urls.add(absolute_url)
                    # Check if it's a listing page that should be crawled further
                    elif self._is_product_listing_page(absolute_url) and absolute_url not in self.visited_urls:
                        queue.append(absolute_url)
                
                # Limit crawling to avoid infinite loops
                if len(self.visited_urls) > 100:
                    logger.info("Reached crawling limit, stopping discovery")
                    break
                    
            except Exception as e:
                logger.error(f"Error parsing {url}: {e}")
                continue
            
            self._crawl_with_delay()
        
        logger.info(f"Discovered {len(self.product_urls)} product URLs")
        return self.product_urls
    
    def extract_product_data(self, product_url: str) -> Optional[Dict]:
        """Extract product data from a product detail page"""
        logger.info(f"Extracting product data from: {product_url}")
        
        response = self._make_request(product_url)
        if not response:
            return None
        
        try:
            soup = BeautifulSoup(response.content, 'lxml')
            
            # Extract product name
            name = None
            # Try h1 first
            h1 = soup.find('h1')
            if h1:
                name = h1.get_text(strip=True)
            
            # Fallback to h2
            if not name:
                h2 = soup.find('h2')
                if h2:
                    name = h2.get_text(strip=True)
            
            # Fallback to og:title
            if not name:
                og_title = soup.find('meta', property='og:title')
                if og_title and og_title.get('content'):
                    name = og_title['content'].strip()
            
            # Fallback to title meta property
            if not name:
                title_meta = soup.find('meta', property='title')
                if title_meta and title_meta.get('content'):
                    name = title_meta['content'].strip()
            
            # Fallback to page title
            if not name:
                title_tag = soup.find('title')
                if title_tag:
                    # Clean up title
                    title_text = title_tag.get_text(strip=True)
                    # Extract product name from title - remove "Buy", "At Best Price Online", "| Aashirvaad" etc.
                    name = re.sub(r'Buy\s+(.+?)\s+(At\s+Best\s+Price\s+Online|Online)\s+.*?\|\s+Aashirvaad.*$', r'\1', title_text, flags=re.IGNORECASE)
                    if not name or len(name) > 100:  # If regex didn't work well
                        # Try simpler extraction
                        name = title_text.split('|')[0].replace('Buy ', '').replace(' At Best Price Online', '').strip()
                    # Further cleanup - remove any remaining "At" or price references
                    name = re.sub(r'\s+At\s+.*$', '', name, flags=re.IGNORECASE).strip()
                    # Final cleanup - remove any remaining "At Best Price Online" etc.
                    name = re.sub(r'\s+(At\s+Best\s+Price\s+Online|Online).*$', '', name, flags=re.IGNORECASE).strip()
            
            # Extract image URL
            image_url = None
            # Try og:image first
            og_image = soup.find('meta', property='og:image')
            if og_image and og_image.get('content'):
                image_url = self._get_absolute_url(og_image['content'])
            
            # Fallback to common product image selectors
            if not image_url:
                selectors = [
                    'img.product-image',
                    'img.product-img',
                    '.product-image img',
                    '.product-img img',
                    '.main-image img',
                    'picture img',
                    '.product-photo img'
                ]
                
                for selector in selectors:
                    img = soup.select_one(selector)
                    if img and img.get('src'):
                        image_url = self._get_absolute_url(img['src'])
                        break
            
            # If still no image, try to find the first non-logo image (be more permissive)
            if not image_url:
                images = soup.find_all('img')
                for img in images:
                    # Try multiple attributes
                    src = img.get('src') or img.get('data-src') or img.get('data-lazy')
                    if src and len(src) > 10:  # Just check length, be less restrictive
                        image_url = self._get_absolute_url(src)
                        break
            
            # Extract category from breadcrumbs or page structure
            category = None
            breadcrumb_selectors = [
                '.breadcrumb a',
                '.breadcrumbs a',
                '.breadcrumb-item a',
                'nav[aria-label="breadcrumb"] a'
            ]
            
            for selector in breadcrumb_selectors:
                breadcrumbs = soup.select(selector)
                if breadcrumbs and len(breadcrumbs) > 1:
                    # Take the last breadcrumb as category (excluding the current page)
                    category = breadcrumbs[-2].get_text(strip=True)
                    break
            
            # If no breadcrumbs, try to infer from URL path
            if not category:
                path_parts = urllib.parse.urlparse(product_url).path.split('/')
                if len(path_parts) >= 3:
                    # Get the category part (second to last before product name)
                    category_part = path_parts[-2]
                    if category_part and category_part not in ['our-products']:
                        category = category_part.replace('-', ' ').title()
            
            # Validate required fields
            if not name or not image_url:
                logger.warning(f"Skipping {product_url}: missing name or image")
                logger.debug(f"  Name extracted: {repr(name)}")
                logger.debug(f"  Image URL extracted: {repr(image_url)}")
                return None
            
            return {
                'name': name,
                'image_url': image_url,
                'product_url': product_url,
                'category': category or 'Unknown',
                'brand': 'Aashirvaad'
            }
            
        except Exception as e:
            logger.error(f"Error extracting data from {product_url}: {e}")
            return None
    
    def scrape_products(self) -> List[Dict]:
        """Main scraping method"""
        logger.info("Starting Aashirvaad products scraping")
        
        # Discover product URLs
        product_urls = self.discover_product_urls()
        
        # Extract data from each product URL
        for product_url in product_urls:
            product_data = self.extract_product_data(product_url)
            if product_data:
                self.scraped_products.append(product_data)
            
            self._crawl_with_delay()
        
        # Deduplicate by product_url (shouldn't be necessary but just in case)
        unique_products = {}
        for product in self.scraped_products:
            unique_products[product['product_url']] = product
        
        final_products = list(unique_products.values())
        logger.info(f"Successfully scraped {len(final_products)} unique products")
        
        return final_products
    
    def save_to_json(self, products: List[Dict], output_path: str):
        """Save products to JSON file"""
        output_file = Path(output_path)
        output_file.parent.mkdir(parents=True, exist_ok=True)
        
        with open(output_file, 'w', encoding='utf-8') as f:
            json.dump(products, f, indent=2, ensure_ascii=False)
        
        logger.info(f"Saved {len(products)} products to {output_path}")


def main():
    parser = argparse.ArgumentParser(description='Scrape Aashirvaad products')
    parser.add_argument(
        '--output',
        default='data/aashirvaad_products.json',
        help='Output JSON file path (default: data/aashirvaad_products.json)'
    )
    
    args = parser.parse_args()
    
    scraper = AashirvaadScraper()
    products = scraper.scrape_products()
    scraper.save_to_json(products, args.output)


if __name__ == '__main__':
    main()