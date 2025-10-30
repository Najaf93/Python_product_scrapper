#!/usr/bin/env python3
"""
Smoke test for Aashirvaad products scraper output
"""

import json
import sys
from pathlib import Path


def test_scraper_output(json_file_path: str):
    """Test the scraper output JSON file"""
    print(f"Testing scraper output: {json_file_path}")
    
    # Check if file exists
    file_path = Path(json_file_path)
    if not file_path.exists():
        print(f"❌ FAIL: Output file does not exist: {json_file_path}")
        return False
    
    try:
        # Load and parse JSON
        with open(file_path, 'r', encoding='utf-8') as f:
            data = json.load(f)
        
        # Check if it's a list
        if not isinstance(data, list):
            print(f"❌ FAIL: JSON root is not a list")
            return False
        
        # Check minimum number of items
        if len(data) <= 10:
            print(f"❌ FAIL: Too few items ({len(data)}), expected > 10")
            return False
        
        # Check required fields for each item
        required_fields = ['name', 'image_url', 'product_url', 'brand']
        
        for i, item in enumerate(data):
            if not isinstance(item, dict):
                print(f"❌ FAIL: Item {i} is not an object")
                return False
            
            for field in required_fields:
                if field not in item:
                    print(f"❌ FAIL: Item {i} missing required field: {field}")
                    return False
                
                if not item[field] or not isinstance(item[field], str):
                    print(f"❌ FAIL: Item {i} field '{field}' is empty or not a string")
                    return False
            
            # Check brand is correct
            if item['brand'] != 'Aashirvaad':
                print(f"❌ FAIL: Item {i} has incorrect brand: {item['brand']}")
                return False
            
            # Check URL formats
            if not (item['image_url'].startswith('http://') or item['image_url'].startswith('https://')):
                print(f"❌ FAIL: Item {i} has invalid image_url format: {item['image_url']}")
                return False
            
            if not (item['product_url'].startswith('http://') or item['product_url'].startswith('https://')):
                print(f"❌ FAIL: Item {i} has invalid product_url format: {item['product_url']}")
                return False
        
        # Check for duplicates by product_url
        product_urls = [item['product_url'] for item in data]
        if len(product_urls) != len(set(product_urls)):
            print(f"❌ FAIL: Duplicate product URLs found")
            return False
        
        print(f"✅ PASS: All tests passed!")
        print(f"   - File exists and is valid JSON")
        print(f"   - Contains {len(data)} items (> 10 as required)")
        print(f"   - All items have required fields: {', '.join(required_fields)}")
        print(f"   - All items have correct brand: 'Aashirvaad'")
        print(f"   - All URLs are in correct format")
        print(f"   - No duplicate product URLs found")
        
        return True
        
    except json.JSONDecodeError as e:
        print(f"❌ FAIL: Invalid JSON format: {e}")
        return False
    except Exception as e:
        print(f"❌ FAIL: Unexpected error: {e}")
        return False


def main():
    import argparse
    
    parser = argparse.ArgumentParser(description='Test Aashirvaad scraper output')
    parser.add_argument(
        'json_file',
        nargs='?',
        default='data/aashirvaad_products.json',
        help='Path to the JSON file to test (default: data/aashirvaad_products.json)'
    )
    
    args = parser.parse_args()
    
    success = test_scraper_output(args.json_file)
    sys.exit(0 if success else 1)


if __name__ == '__main__':
    main()