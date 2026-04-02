#!/usr/bin/env python3
"""
Script pour télécharger les circulaires depuis circulaires.com

Télécharge toutes les pages de chaque circulaire et crée un PDF par semaine
Détaillants supportés: Adonis, Maxi
"""

import logging
import time
import requests
from pathlib import Path
from datetime import datetime, timedelta
import re
from bs4 import BeautifulSoup
from PIL import Image
from io import BytesIO
import img2pdf

logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')
logger = logging.getLogger(__name__)

# Create flyers directory
# Use absolute path relative to project root to ensure consistency
PROJECT_ROOT = Path(__file__).resolve().parent.parent
FLYERS_DIR = PROJECT_ROOT / "data" / "flyers"
FLYERS_DIR.mkdir(parents=True, exist_ok=True)


def file_exists(retailer_name, date_str):
    """Check if a flyer PDF already exists for this retailer and date"""
    pdf_filename = f"{retailer_name}_{date_str}.pdf"
    pdf_path = FLYERS_DIR / pdf_filename
    return pdf_path.exists()


def save_pdf(image_bytes_list, retailer_name, date_str):
    """Save images as PDF using img2pdf (lossless JPEG embedding), only if file doesn't exist.
    Returns the filename on success, None otherwise."""
    if not image_bytes_list:
        return None

    if file_exists(retailer_name, date_str):
        logger.info(f"  ℹ File already exists: {retailer_name}_{date_str}.pdf (skipped)\n")
        return None

    pdf_filename = f"{retailer_name}_{date_str}.pdf"
    pdf_path = FLYERS_DIR / pdf_filename

    pdf_bytes = img2pdf.convert(image_bytes_list)
    with open(pdf_path, 'wb') as f:
        f.write(pdf_bytes)
    logger.info(f"  ✓ Created PDF: {pdf_filename} ({len(image_bytes_list)} pages)\n")
    return pdf_filename


def _to_jpeg_bytes(raw_bytes):
    """Convert image bytes to JPEG format for lossless PDF embedding.
    If already JPEG, returns original bytes (no re-encoding).
    Otherwise converts to JPEG at quality 95."""
    if raw_bytes[:2] == b'\xff\xd8':
        return raw_bytes

    try:
        img = Image.open(BytesIO(raw_bytes))
        if img.mode == 'RGBA':
            rgb_image = Image.new('RGB', img.size, (255, 255, 255))
            rgb_image.paste(img, mask=img.split()[3])
            img = rgb_image
        elif img.mode != 'RGB':
            img = img.convert('RGB')
        buf = BytesIO()
        img.save(buf, format='JPEG', quality=95)
        return buf.getvalue()
    except Exception as e:
        logger.warning(f"Could not convert image: {e}")
        return None

def _wait_for_network(session, max_wait=180):
    """Wait for network connectivity by pinging circulaires.com.
    Retries every 15 seconds up to max_wait seconds.
    Handles Mac wake-from-sleep where network isn't ready yet."""
    test_url = "https://www.circulaires.com"
    start = time.time()
    attempt = 0
    while time.time() - start < max_wait:
        attempt += 1
        try:
            resp = session.get(test_url, timeout=10)
            if resp.status_code == 200:
                if attempt > 1:
                    logger.info(f"Network ready after {int(time.time() - start)}s ({attempt} attempts)")
                return True
        except Exception as e:
            elapsed = int(time.time() - start)
            logger.warning(f"Network not ready ({elapsed}s elapsed, attempt {attempt}): {e}")
            time.sleep(15)
    logger.error(f"Network not available after {max_wait}s — downloads will likely fail")
    return False


def _date_from_sttr(flyer_url, retailer_name):
    """Extract flyer date from sttr timestamp in URL.

    Circulaires.com encodes the flyer period as a Unix timestamp (sttr=...).
    We round to the previous or same Thursday (flyers start on Thursday).

    Edge case: on Thursday mornings the site may still serve last week's sttr.
    If today is Thursday (or Friday before 6 AM, to handle timezone drift) and
    the sttr resolves to LAST Thursday, we return THIS Thursday's date instead,
    so that save_pdf won't skip the download because last week's file already exists.
    """
    match = re.search(r'sttr=(\d+)', flyer_url)
    if not match:
        return None
    timestamp = int(match.group(1))
    date_from_ts = datetime.fromtimestamp(timestamp)
    days_since_thursday = (date_from_ts.weekday() - 3) % 7
    start_date = date_from_ts - timedelta(days=days_since_thursday)

    # Check if sttr is stale: today is Thursday (or early Friday) but sttr gives last week
    now = datetime.now()
    today_weekday = now.weekday()  # 3 = Thursday
    is_flyer_day = today_weekday == 3 or (today_weekday == 4 and now.hour < 6)
    if is_flyer_day:
        this_thursday = now - timedelta(days=(now.weekday() - 3) % 7)
        this_thursday = this_thursday.replace(hour=0, minute=0, second=0, microsecond=0)
        if start_date < this_thursday:
            logger.info(f"DEBUG [{retailer_name}]: sttr gives {start_date.strftime('%Y%m%d')} but today is Thursday — using {this_thursday.strftime('%Y%m%d')}")
            start_date = this_thursday

    logger.info(f"DEBUG [{retailer_name}]: Date from sttr timestamp: {start_date.strftime('%Y%m%d')} (jeudi)")
    return start_date.strftime("%Y%m%d")


def _get_fullsize_image_urls(session, soup, path_match):
    """Extract full-size image URLs by following onclick zoom popup handlers.

    On circulaires.com, each flyer image has an onclick that opens a popup page
    (imageform mode). That popup contains an <img id="fullimage"> with the actual
    full-resolution image URL (image mode). This function follows that chain.

    Returns list of (full_url, label_hint) tuples. Falls back to thumb img tags
    if no onclick handlers are found.
    """
    # Step 1: Find imageform URLs from onclick handlers
    imageform_paths = []
    for elem in soup.find_all(attrs={'onclick': True}):
        onclick = elem.get('onclick', '')
        match = re.search(r"window\.open\('([^']+)'", onclick)
        if match:
            path = match.group(1)
            if path_match in path and 'flyer=' in path:
                imageform_paths.append(path)

    if imageform_paths:
        # Step 2: Fetch each popup page and extract the fullimage src
        urls = []
        for imageform_path in imageform_paths:
            try:
                resp = session.get(f"https://www.circulaires.com{imageform_path}", timeout=15)
                popup_soup = BeautifulSoup(resp.text, 'html.parser')
                fullimg = popup_soup.find('img', id='fullimage')
                if fullimg:
                    src = fullimg.get('src', '')
                    if src:
                        url = f"https://www.circulaires.com{src}" if src.startswith('/') else src
                        urls.append(url)
            except Exception as e:
                logger.warning(f"  Failed to fetch fullsize image from {imageform_path}: {e}")
        if urls:
            return urls

    # Fallback: use thumb img tags directly
    urls = []
    for img in soup.find_all('img'):
        src = img.get('src', '')
        if path_match in src and 'flyer=' in src:
            if not any(x in src for x in ['.gif', '.png', 'icon', 'logo', 'button']):
                url = f"https://www.circulaires.com{src}" if src.startswith('/') else src
                urls.append(url)
    return urls


ADONIS_URL = "https://circulaires.com/d/flyers.do?ref=circulaires.com&n=q&sname=marche-adonis&region=Montreal&str=4414869"
MAXI_URL = "https://www.circulaires.com/maxi/circulaire/?ref=circulaires.com&n=&p=&sname=maxi&region=&str=4414869"
IGA_URL = "https://www.circulaires.com/supermarche-iga/circulaire/?ref=circulaires.com&n=&p=&sname=iga&region=&str=4414869"
METRO_URL = "https://www.circulaires.com/metro/circulaire/?ref=circulaires.com&n=&p=&pr=&sname=metro&region=&str=4414869"
SUPERC_URL = "https://www.circulaires.com/superc/circulaire/?ref=circulaires.com&n=&p=&sname=superc&region=&str=4414869"
PROVIGO_URL = "https://www.circulaires.com/provigo/circulaire/?ref=circulaires.com&n=&p=&sname=provigo&region=&str=4414869"


class MaxiDownloader:
    """Download all pages of Maxi flyers from circulaires.com"""
    
    def __init__(self):
        self.session = requests.Session()
        self.session.headers.update({
            'User-Agent': 'Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36'
        })
        self.flyer_url = None  # Store the flyer URL to extract date from sttr param
    
    def download(self):
        """Download Maxi flyers. Returns {retailer, files_created, success, error}."""
        result = {'retailer': 'maxi', 'files_created': [], 'success': False, 'error': None}
        logger.info("Processing MAXI...")

        try:
            logger.info(f"Fetching circulaire: {MAXI_URL}\n")
            resp = self.session.get(MAXI_URL, timeout=15)
            resp.raise_for_status()

            soup = BeautifulSoup(resp.text, 'html.parser')

            # Step 1: Find the current week's flyer link (contains sttr=)
            flyer_url = None
            for link in soup.find_all('a', href=True):
                href = link.get('href', '')
                if 'sttr=' in href and 'maxi' in href:
                    flyer_url = href
                    if not flyer_url.startswith('http'):
                        flyer_url = "https://www.circulaires.com" + flyer_url
                    break

            if flyer_url:
                logger.info(f"Found current flyer URL: {flyer_url}")
                self.flyer_url = flyer_url  # Store for date extraction
                resp = self.session.get(flyer_url, timeout=15)
                soup = BeautifulSoup(resp.text, 'html.parser')
            else:
                logger.warning("Could not find specific flyer URL, trying to parse main page directly...")

            # Extract page links and flyer codes - use dict to avoid duplicates
            page_dict = {}
            for link in soup.find_all('a', href=True):
                href = link.get('href', '')
                text = link.get_text(strip=True)

                if '/maxi/circulaire/index.do' in href:
                    match = re.search(r'flyer=([^&"\']+)', href)
                    if match:
                        flyer = match.group(1)
                        try:
                            page_num = int(text.replace('\xa0', '').strip())
                            # Only add if not already present (avoid duplicates)
                            if page_num not in page_dict:
                                page_dict[page_num] = (flyer, href)
                        except:
                            pass

            if not page_dict:
                logger.warning("No pages found for Maxi")
                return result

            # Convert to sorted list
            page_data = [(num, flyer, href) for num, (flyer, href) in sorted(page_dict.items())]
            num_pages = len(page_data)

            logger.info(f"Found {num_pages} pages\n")

            # Download all pages (with retry on failure)
            created = self._download_pages(page_data)
            if not created and page_data:
                logger.warning(f"Maxi: 0 images downloaded, retrying in 30s...")
                time.sleep(30)
                created = self._download_pages(page_data)
            if created:
                result['files_created'].append(created)
            elif page_data:
                logger.error(f"Maxi: Failed to download any page images after retry")
            result['success'] = True

        except Exception as e:
            logger.error(f"Error: {e}")
            result['error'] = str(e)
        return result

    def _download_pages(self, page_data):
        """Download all pages using full-size images from zoom popups.
        Returns the created filename or None."""
        images = []

        for page_num, flyer, href in page_data:
            page_url = f"https://www.circulaires.com{href}"

            try:
                resp = self.session.get(page_url, timeout=15)
                soup = BeautifulSoup(resp.text, 'html.parser')

                img_urls = _get_fullsize_image_urls(self.session, soup, '/maxi/circulaire/index.do')

                for img_idx, img_url in enumerate(img_urls, 1):
                    img_resp = self.session.get(img_url, timeout=15)
                    if img_resp.status_code == 200:
                        jpeg_bytes = _to_jpeg_bytes(img_resp.content)
                        if jpeg_bytes:
                            images.append(jpeg_bytes)
                            file_size_kb = len(img_resp.content) / 1024
                            page_label = f"{page_num}.{img_idx}" if len(img_urls) > 1 else str(page_num)
                            logger.info(f"  ✓ Page {page_label}: {file_size_kb:.1f} KB")
                        else:
                            logger.warning(f"  ✗ Page {page_num}.{img_idx}: Could not process image")

            except Exception as e:
                logger.warning(f"  Error downloading page {page_num}: {e}")

        if images:
            date_str = self._get_date()
            return save_pdf(images, "maxi", date_str)
        return None

    def _get_date(self):
        """Extract date from Maxi flyer URL (sttr timestamp) or page text"""
        try:
            # Strategy 0: Extract date from sttr timestamp in flyer URL
            if self.flyer_url:
                result = _date_from_sttr(self.flyer_url, "Maxi")
                if result:
                    return result
            
            # Fallback: try to get date from page text
            resp = self.session.get(MAXI_URL, timeout=15)
            soup = BeautifulSoup(resp.text, 'html.parser')
            text = soup.get_text(separator=' ', strip=True)
            clean_text = text.lower().replace('1er', '1').replace('1 er', '1')
            
            # Strategy 1: Look for "valide du jeudi 1 janvier au ..."
            match = re.search(r'(?:valide\s+)?du\s+(?:[a-z\.]+\s+)?(\d+)\s+([a-zéû]+).*?au\s+.*?(\d{4})', clean_text)
            if match:
                day = match.group(1)
                month_name = match.group(2)
                year = match.group(3)
                months = {
                    'janvier': '01', 'février': '02', 'mars': '03', 'avril': '04',
                    'mai': '05', 'juin': '06', 'juillet': '07', 'août': '08',
                    'septembre': '09', 'octobre': '10', 'novembre': '11', 'décembre': '12'
                }
                month = months.get(month_name, '01')
                return f"{year}{month}{day.zfill(2)}"
        except:
            pass
        
        return datetime.now().strftime("%Y%m%d")
    
class IgaDownloader:
    """Download all pages of IGA flyers from circulaires.com"""

    def __init__(self):
        self.session = requests.Session()
        self.session.headers.update({
            'User-Agent': 'Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36'
        })
        self.flyer_url = None  # Store the flyer URL to extract date from sttr param

    def download(self):
        """Download IGA flyers. Returns {retailer, files_created, success, error}."""
        result = {'retailer': 'iga', 'files_created': [], 'success': False, 'error': None}
        logger.info("Processing IGA...")

        try:
            logger.info(f"Fetching circulaire: {IGA_URL}\n")
            resp = self.session.get(IGA_URL, timeout=15)
            resp.raise_for_status()

            soup = BeautifulSoup(resp.text, 'html.parser')

            # Step 1: Find the current week's flyer link (contains sttr=)
            flyer_url = None
            for link in soup.find_all('a', href=True):
                href = link.get('href', '')
                if 'sttr=' in href and 'iga' in href:
                    flyer_url = href
                    if not flyer_url.startswith('http'):
                        flyer_url = "https://www.circulaires.com" + flyer_url
                    break

            if flyer_url:
                logger.info(f"Found current flyer URL: {flyer_url}")
                self.flyer_url = flyer_url  # Store for date extraction
                resp = self.session.get(flyer_url, timeout=15)
                soup = BeautifulSoup(resp.text, 'html.parser')
            else:
                logger.warning("Could not find specific flyer URL, trying to parse main page directly...")

            # Extract page links and flyer codes - use dict to avoid duplicates
            page_dict = {}
            for link in soup.find_all('a', href=True):
                href = link.get('href', '')
                text = link.get_text(strip=True)

                if '/supermarche-iga/circulaire/index.do' in href:
                    match = re.search(r'flyer=([^&"\']+)', href)
                    if match:
                        flyer = match.group(1)
                        try:
                            page_num = int(text.replace('\xa0', '').strip())
                            if page_num not in page_dict:
                                page_dict[page_num] = (flyer, href)
                        except:
                            pass

            if not page_dict:
                logger.warning("No pages found for IGA")
                return result

            page_data = [(num, flyer, href) for num, (flyer, href) in sorted(page_dict.items())]
            logger.info(f"Found {len(page_data)} pages\n")

            created = self._download_pages(page_data)
            if not created and page_data:
                logger.warning(f"IGA: 0 images downloaded, retrying in 30s...")
                time.sleep(30)
                created = self._download_pages(page_data)
            if created:
                result['files_created'].append(created)
            elif page_data:
                logger.error(f"IGA: Failed to download any page images after retry")
            result['success'] = True

        except Exception as e:
            logger.error(f"Error: {e}")
            result['error'] = str(e)
        return result

    def _download_pages(self, page_data):
        """Download all pages using full-size images from zoom popups"""
        images = []

        for page_num, flyer, href in page_data:
            page_url = f"https://www.circulaires.com{href}"

            try:
                resp = self.session.get(page_url, timeout=15)
                soup = BeautifulSoup(resp.text, 'html.parser')

                img_urls = _get_fullsize_image_urls(self.session, soup, '/supermarche-iga/circulaire/index.do')

                for img_idx, img_url in enumerate(img_urls, 1):
                    img_resp = self.session.get(img_url, timeout=15)
                    if img_resp.status_code == 200:
                        jpeg_bytes = _to_jpeg_bytes(img_resp.content)
                        if jpeg_bytes:
                            images.append(jpeg_bytes)
                            file_size_kb = len(img_resp.content) / 1024
                            page_label = f"{page_num}.{img_idx}" if len(img_urls) > 1 else str(page_num)
                            logger.info(f"  ✓ Page {page_label}: {file_size_kb:.1f} KB")
                        else:
                            logger.warning(f"  ✗ Page {page_num}.{img_idx}: Could not process image")

            except Exception as e:
                logger.warning(f"  Error downloading page {page_num}: {e}")

        if images:
            date_str = self._get_date()
            return save_pdf(images, "iga", date_str)
        return None

    def _get_date(self):
        """Extract date from IGA flyer URL (sttr timestamp) or page text"""
        try:
            # Strategy 0: Extract date from sttr timestamp in flyer URL
            if self.flyer_url:
                result = _date_from_sttr(self.flyer_url, "IGA")
                if result:
                    return result

            # Fallback: try to get date from page text
            resp = self.session.get(IGA_URL, timeout=15)
            soup = BeautifulSoup(resp.text, 'html.parser')
            text = soup.get_text(separator=' ', strip=True)

            # Normalize text
            clean_text = text.lower().replace('1er', '1').replace('1 er', '1')

            # Strategy 1: Look for numeric date "Du 1-01-2026"
            match = re.search(r'du\s+(\d{1,2})-(\d{1,2})-(\d{4})', clean_text)
            if match:
                day, month, year = match.groups()
                return f"{year}{month.zfill(2)}{day.zfill(2)}"

            # Strategy 2: Look for explicit start date with year "Du 1 janvier 2026"
            match = re.search(r'(?:valide\s+)?du\s+(?:[a-z\.]+\s+)?(\d+)\s+([a-zéû]+)\s+(\d{4})', clean_text)

            # Strategy 3: Look for start date without year, take year from end date
            if not match:
                match = re.search(r'(?:valide\s+)?du\s+(?:[a-z\.]+\s+)?(\d+)\s+([a-zéû]+).*?au\s+.*?\s+(\d{4})', clean_text)

            if match:
                day = match.group(1)
                month_name = match.group(2)
                year = match.group(3)

                months = {
                    'janvier': '01', 'février': '02', 'mars': '03', 'avril': '04',
                    'mai': '05', 'juin': '06', 'juillet': '07', 'août': '08',
                    'septembre': '09', 'octobre': '10', 'novembre': '11', 'décembre': '12'
                }

                month = months.get(month_name, '01')
                return f"{year}{month}{day.zfill(2)}"
        except:
            pass

        return datetime.now().strftime("%Y%m%d")

class MetroDownloader:
    """Download all pages of Metro flyers from circulaires.com"""
    
    def __init__(self):
        self.session = requests.Session()
        self.session.headers.update({
            'User-Agent': 'Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36'
        })
        self.flyer_url = None  # Store the flyer URL to extract date from sttr param
    
    def download(self):
        """Download Metro flyers. Returns {retailer, files_created, success, error}."""
        result = {'retailer': 'metro', 'files_created': [], 'success': False, 'error': None}
        logger.info("Processing METRO...")

        try:
            logger.info(f"Fetching circulaire: {METRO_URL}\n")
            resp = self.session.get(METRO_URL, timeout=15)
            resp.raise_for_status()

            soup = BeautifulSoup(resp.text, 'html.parser')

            flyer_url = None
            for link in soup.find_all('a', href=True):
                href = link.get('href', '')
                if 'sttr=' in href and 'metro' in href:
                    flyer_url = href
                    if not flyer_url.startswith('http'):
                        flyer_url = "https://www.circulaires.com" + flyer_url
                    break

            if flyer_url:
                logger.info(f"Found current flyer URL: {flyer_url}")
                self.flyer_url = flyer_url
                resp = self.session.get(flyer_url, timeout=15)
                soup = BeautifulSoup(resp.text, 'html.parser')
            else:
                logger.warning("Could not find specific flyer URL, trying to parse main page directly...")

            page_dict = {}
            for link in soup.find_all('a', href=True):
                href = link.get('href', '')
                text = link.get_text(strip=True)

                if '/metro/circulaire/index.do' in href:
                    match = re.search(r'flyer=([^&"\']+)', href)
                    if match:
                        flyer = match.group(1)
                        try:
                            page_num = int(text.replace('\xa0', '').strip())
                            if page_num not in page_dict:
                                page_dict[page_num] = (flyer, href)
                        except:
                            pass

            if not page_dict:
                logger.warning("No pages found for Metro")
                return result

            page_data = [(num, flyer, href) for num, (flyer, href) in sorted(page_dict.items())]
            logger.info(f"Found {len(page_data)} pages\n")

            created = self._download_pages(page_data)
            if not created and page_data:
                logger.warning(f"Metro: 0 images downloaded, retrying in 30s...")
                time.sleep(30)
                created = self._download_pages(page_data)
            if created:
                result['files_created'].append(created)
            elif page_data:
                logger.error(f"Metro: Failed to download any page images after retry")
            result['success'] = True

        except Exception as e:
            logger.error(f"Error: {e}")
            result['error'] = str(e)
        return result

    def _download_pages(self, page_data):
        """Download all pages using full-size images from zoom popups"""
        images = []

        for page_num, flyer, href in page_data:
            page_url = f"https://www.circulaires.com{href}"

            try:
                resp = self.session.get(page_url, timeout=15)
                soup = BeautifulSoup(resp.text, 'html.parser')

                img_urls = _get_fullsize_image_urls(self.session, soup, '/metro/circulaire/index.do')

                for img_idx, img_url in enumerate(img_urls, 1):
                    img_resp = self.session.get(img_url, timeout=15)
                    if img_resp.status_code == 200:
                        jpeg_bytes = _to_jpeg_bytes(img_resp.content)
                        if jpeg_bytes:
                            images.append(jpeg_bytes)
                            file_size_kb = len(img_resp.content) / 1024
                            page_label = f"{page_num}.{img_idx}" if len(img_urls) > 1 else str(page_num)
                            logger.info(f"  ✓ Page {page_label}: {file_size_kb:.1f} KB")
                        else:
                            logger.warning(f"  ✗ Page {page_num}.{img_idx}: Could not process image")

            except Exception as e:
                logger.warning(f"  Error downloading page {page_num}: {e}")

        if images:
            date_str = self._get_date()
            return save_pdf(images, "metro", date_str)
        return None

    def _get_date(self):
        """Extract date from Metro flyer URL (sttr timestamp) or page text"""
        try:
            # Strategy 0: Extract date from sttr timestamp in flyer URL
            if self.flyer_url:
                result = _date_from_sttr(self.flyer_url, "Metro")
                if result:
                    return result
            
            # Fallback: try to get date from page text
            resp = self.session.get(METRO_URL, timeout=15)
            soup = BeautifulSoup(resp.text, 'html.parser')
            text = soup.get_text(separator=' ', strip=True)
            clean_text = text.lower().replace('1er', '1').replace('1 er', '1')
            
            # Strategy 1: Look for "valide du jeudi 1 janvier au ..."
            match = re.search(r'(?:valide\s+)?du\s+(?:[a-z\.]+\s+)?(\d+)\s+([a-zéû]+).*?au\s+.*?(\d{4})', clean_text)
            if match:
                day = match.group(1)
                month_name = match.group(2)
                year = match.group(3)
                months = {
                    'janvier': '01', 'février': '02', 'mars': '03', 'avril': '04',
                    'mai': '05', 'juin': '06', 'juillet': '07', 'août': '08',
                    'septembre': '09', 'octobre': '10', 'novembre': '11', 'décembre': '12'
                }
                month = months.get(month_name, '01')
                return f"{year}{month}{day.zfill(2)}"
        except:
            pass
        
        return datetime.now().strftime("%Y%m%d")
    
class SupercDownloader:
    """Download all pages of Super C flyers from circulaires.com"""
    
    def __init__(self):
        self.session = requests.Session()
        self.session.headers.update({
            'User-Agent': 'Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36'
        })
        self.flyer_url = None  # Store the flyer URL to extract date from sttr param
    
    def download(self):
        """Download Super C flyers. Returns {retailer, files_created, success, error}."""
        result = {'retailer': 'superc', 'files_created': [], 'success': False, 'error': None}
        logger.info("Processing SUPER C...")

        try:
            logger.info(f"Fetching circulaire: {SUPERC_URL}\n")
            resp = self.session.get(SUPERC_URL, timeout=15)
            resp.raise_for_status()

            soup = BeautifulSoup(resp.text, 'html.parser')

            flyer_url = None
            for link in soup.find_all('a', href=True):
                href = link.get('href', '')
                if 'sttr=' in href and 'superc' in href:
                    flyer_url = href
                    if not flyer_url.startswith('http'):
                        flyer_url = "https://www.circulaires.com" + flyer_url
                    break

            if flyer_url:
                logger.info(f"Found current flyer URL: {flyer_url}")
                self.flyer_url = flyer_url
                resp = self.session.get(flyer_url, timeout=15)
                soup = BeautifulSoup(resp.text, 'html.parser')
            else:
                logger.warning("Could not find specific flyer URL, trying to parse main page directly...")

            page_dict = {}
            for link in soup.find_all('a', href=True):
                href = link.get('href', '')
                text = link.get_text(strip=True)

                if '/superc/circulaire/index.do' in href:
                    match = re.search(r'flyer=([^&"\']+)', href)
                    if match:
                        flyer = match.group(1)
                        try:
                            page_num = int(text.replace('\xa0', '').strip())
                            if page_num not in page_dict:
                                page_dict[page_num] = (flyer, href)
                        except:
                            pass

            if not page_dict:
                logger.warning("No pages found for Super C")
                return result

            page_data = [(num, flyer, href) for num, (flyer, href) in sorted(page_dict.items())]
            logger.info(f"Found {len(page_data)} pages\n")

            created = self._download_pages(page_data)
            if not created and page_data:
                logger.warning(f"Super C: 0 images downloaded, retrying in 30s...")
                time.sleep(30)
                created = self._download_pages(page_data)
            if created:
                result['files_created'].append(created)
            elif page_data:
                logger.error(f"Super C: Failed to download any page images after retry")
            result['success'] = True

        except Exception as e:
            logger.error(f"Error: {e}")
            result['error'] = str(e)
        return result

    def _download_pages(self, page_data):
        """Download all pages using full-size images from zoom popups"""
        images = []

        for page_num, flyer, href in page_data:
            page_url = f"https://www.circulaires.com{href}"

            try:
                resp = self.session.get(page_url, timeout=15)
                soup = BeautifulSoup(resp.text, 'html.parser')

                img_urls = _get_fullsize_image_urls(self.session, soup, '/superc/circulaire/index.do')

                for img_idx, img_url in enumerate(img_urls, 1):
                    img_resp = self.session.get(img_url, timeout=15)
                    if img_resp.status_code == 200:
                        jpeg_bytes = _to_jpeg_bytes(img_resp.content)
                        if jpeg_bytes:
                            images.append(jpeg_bytes)
                            file_size_kb = len(img_resp.content) / 1024
                            page_label = f"{page_num}.{img_idx}" if len(img_urls) > 1 else str(page_num)
                            logger.info(f"  ✓ Page {page_label}: {file_size_kb:.1f} KB")
                        else:
                            logger.warning(f"  ✗ Page {page_num}.{img_idx}: Could not process image")

            except Exception as e:
                logger.warning(f"  Error downloading page {page_num}: {e}")

        if images:
            date_str = self._get_date()
            return save_pdf(images, "superc", date_str)
        return None

    def _get_date(self):
        """Extract date from Super C flyer URL (sttr timestamp) or page text"""
        try:
            # Strategy 0: Extract date from sttr timestamp in flyer URL
            if self.flyer_url:
                result = _date_from_sttr(self.flyer_url, "Super C")
                if result:
                    return result
            
            # Fallback: try to get date from page text
            resp = self.session.get(SUPERC_URL, timeout=15)
            soup = BeautifulSoup(resp.text, 'html.parser')
            text = soup.get_text(separator=' ', strip=True)
            clean_text = text.lower().replace('1er', '1').replace('1 er', '1')
            
            # Strategy 1: Look for "valide du jeudi 1 janvier au ..."
            match = re.search(r'(?:valide\s+)?du\s+(?:[a-z\.]+\s+)?(\d+)\s+([a-zéû]+).*?au\s+.*?(\d{4})', clean_text)
            if match:
                day = match.group(1)
                month_name = match.group(2)
                year = match.group(3)
                months = {
                    'janvier': '01', 'février': '02', 'mars': '03', 'avril': '04',
                    'mai': '05', 'juin': '06', 'juillet': '07', 'août': '08',
                    'septembre': '09', 'octobre': '10', 'novembre': '11', 'décembre': '12'
                }
                month = months.get(month_name, '01')
                return f"{year}{month}{day.zfill(2)}"
        except:
            pass
        
        return datetime.now().strftime("%Y%m%d")
    
class ProvigoDownloader:
    """Download all pages of Provigo flyers from circulaires.com"""

    def __init__(self):
        self.session = requests.Session()
        self.session.headers.update({
            'User-Agent': 'Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36'
        })
        self.flyer_url = None  # Store the flyer URL to extract date from sttr param

    def download(self):
        """Download Provigo flyers. Returns {retailer, files_created, success, error}."""
        result = {'retailer': 'provigo', 'files_created': [], 'success': False, 'error': None}
        logger.info("Processing PROVIGO...")

        try:
            logger.info(f"Fetching circulaire: {PROVIGO_URL}\n")
            resp = self.session.get(PROVIGO_URL, timeout=15)
            resp.raise_for_status()

            soup = BeautifulSoup(resp.text, 'html.parser')

            flyer_url = None
            for link in soup.find_all('a', href=True):
                href = link.get('href', '')
                if 'sttr=' in href and 'provigo' in href:
                    flyer_url = href
                    if not flyer_url.startswith('http'):
                        flyer_url = "https://www.circulaires.com" + flyer_url
                    break

            if flyer_url:
                logger.info(f"Found current flyer URL: {flyer_url}")
                self.flyer_url = flyer_url
                resp = self.session.get(flyer_url, timeout=15)
                soup = BeautifulSoup(resp.text, 'html.parser')
            else:
                logger.warning("Could not find specific flyer URL, trying to parse main page directly...")

            page_dict = {}
            for link in soup.find_all('a', href=True):
                href = link.get('href', '')
                text = link.get_text(strip=True)

                if '/provigo/circulaire/index.do' in href:
                    match = re.search(r'flyer=([^&"\']+)', href)
                    if match:
                        flyer = match.group(1)
                        try:
                            page_num = int(text.replace('\xa0', '').strip())
                            if page_num not in page_dict:
                                page_dict[page_num] = (flyer, href)
                        except:
                            pass

            if not page_dict:
                logger.warning("No pages found for Provigo")
                return result

            page_data = [(num, flyer, href) for num, (flyer, href) in sorted(page_dict.items())]
            logger.info(f"Found {len(page_data)} pages\n")

            created = self._download_pages(page_data)
            if not created and page_data:
                logger.warning(f"Provigo: 0 images downloaded, retrying in 30s...")
                time.sleep(30)
                created = self._download_pages(page_data)
            if created:
                result['files_created'].append(created)
            elif page_data:
                logger.error(f"Provigo: Failed to download any page images after retry")
            result['success'] = True

        except Exception as e:
            logger.error(f"Error: {e}")
            result['error'] = str(e)
        return result

    def _download_pages(self, page_data):
        """Download all pages using full-size images from zoom popups"""
        images = []

        for page_num, flyer, href in page_data:
            page_url = f"https://www.circulaires.com{href}"

            try:
                resp = self.session.get(page_url, timeout=15)
                soup = BeautifulSoup(resp.text, 'html.parser')

                img_urls = _get_fullsize_image_urls(self.session, soup, '/provigo/circulaire/index.do')

                for img_idx, img_url in enumerate(img_urls, 1):
                    img_resp = self.session.get(img_url, timeout=15)
                    if img_resp.status_code == 200:
                        jpeg_bytes = _to_jpeg_bytes(img_resp.content)
                        if jpeg_bytes:
                            images.append(jpeg_bytes)
                            file_size_kb = len(img_resp.content) / 1024
                            page_label = f"{page_num}.{img_idx}" if len(img_urls) > 1 else str(page_num)
                            logger.info(f"  ✓ Page {page_label}: {file_size_kb:.1f} KB")
                        else:
                            logger.warning(f"  ✗ Page {page_num}.{img_idx}: Could not process image")

            except Exception as e:
                logger.warning(f"  Error downloading page {page_num}: {e}")

        if images:
            date_str = self._get_date()
            return save_pdf(images, "provigo", date_str)
        return None

    def _get_date(self):
        """Extract date from Provigo flyer URL (sttr timestamp) or page text"""
        try:
            # Strategy 0: Extract date from sttr timestamp in flyer URL
            if self.flyer_url:
                result = _date_from_sttr(self.flyer_url, "Provigo")
                if result:
                    return result

            # Fallback: try to get date from page text
            resp = self.session.get(PROVIGO_URL, timeout=15)
            soup = BeautifulSoup(resp.text, 'html.parser')
            text = soup.get_text(separator=' ', strip=True)

            # Normalize text
            clean_text = text.lower().replace('1er', '1').replace('1 er', '1')

            # Strategy 1: Look for numeric date "Du 1-01-2026"
            match = re.search(r'du\s+(\d{1,2})-(\d{1,2})-(\d{4})', clean_text)
            if match:
                day, month, year = match.groups()
                return f"{year}{month.zfill(2)}{day.zfill(2)}"

            # Strategy 2: Look for explicit start date with year "Du 1 janvier 2026"
            match = re.search(r'(?:valide\s+)?du\s+(?:[a-z\.]+\s+)?(\d+)\s+([a-zéû]+)\s+(\d{4})', clean_text)

            # Strategy 3: Look for start date without year, take year from end date
            if not match:
                match = re.search(r'(?:valide\s+)?du\s+(?:[a-z\.]+\s+)?(\d+)\s+([a-zéû]+).*?au\s+.*?\s+(\d{4})', clean_text)

            if match:
                day = match.group(1)
                month_name = match.group(2)
                year = match.group(3)

                months = {
                    'janvier': '01', 'février': '02', 'mars': '03', 'avril': '04',
                    'mai': '05', 'juin': '06', 'juillet': '07', 'août': '08',
                    'septembre': '09', 'octobre': '10', 'novembre': '11', 'décembre': '12'
                }

                month = months.get(month_name, '01')
                return f"{year}{month}{day.zfill(2)}"
        except:
            pass

        return datetime.now().strftime("%Y%m%d")
    
class AdonisDownloader:
    """Download all pages of Adonis flyers from circulaires.com"""
    
    def __init__(self):
        self.session = requests.Session()
        self.session.headers.update({
            'User-Agent': 'Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36'
        })
    
    def download(self):
        """Download all Adonis flyer pages. Returns {retailer, files_created, success, error}."""
        result = {'retailer': 'adonis', 'files_created': [], 'success': False, 'error': None}
        logger.info("=" * 60)
        logger.info("Adonis Flyer Downloader - circulaires.com")
        logger.info("=" * 60 + "\n")

        try:
            logger.info(f"Fetching flyer list: {ADONIS_URL}\n")
            resp = self.session.get(ADONIS_URL, timeout=15)
            resp.raise_for_status()

            soup = BeautifulSoup(resp.text, 'html.parser')

            flyer_divs = soup.find_all('div', class_='flyers')

            if not flyer_divs:
                logger.info("No flyers found on landing page, looking for redirect link...")
                flyer_url = None
                for link in soup.find_all('a', href=True):
                    href = link.get('href', '')
                    if 'str=' in href and 'marche-adonis' in href:
                        flyer_url = href
                        if not flyer_url.startswith('http'):
                            flyer_url = "https://circulaires.com/d/" + flyer_url if not flyer_url.startswith('/') else "https://circulaires.com" + flyer_url
                        break

                if flyer_url:
                    if '®ion=' in flyer_url:
                        flyer_url = flyer_url.replace('®ion=', '&region=')
                    if 'region=' in flyer_url and 'region=Montreal' not in flyer_url:
                        flyer_url = flyer_url.replace('region=', 'region=Montreal')
                    elif 'region' not in flyer_url:
                        flyer_url += "&region=Montreal"

                    logger.info(f"Found redirect URL: {flyer_url}")
                    resp = self.session.get(flyer_url, timeout=15)
                    soup = BeautifulSoup(resp.text, 'html.parser')
                    flyer_divs = soup.find_all('div', class_='flyers')

            logger.info(f"Found {len(flyer_divs)} flyer periods\n")

            for flyer_div in flyer_divs:
                created = self._download_flyer_period(flyer_div)
                if created:
                    result['files_created'].append(created)
            result['success'] = True

        except Exception as e:
            logger.error(f"Error: {e}")
            result['error'] = str(e)
        return result
    
    def _download_flyer_period(self, flyer_div):
        """Download all pages for a flyer period. Returns created filename or None."""
        try:
            # Extract week number from img src
            img = flyer_div.find('img')
            if not img:
                return None

            src = img.get('src', '')
            week_match = re.search(r'/(\d+)/', src)
            if not week_match:
                return None
            
            week = week_match.group(1)
            
            # Extract date from fdate div
            fdate_div = flyer_div.find('div', class_='fdate')
            date_text = fdate_div.get_text(strip=True) if fdate_div else ""
            
            # Normalize text: lowercase and handle "1er"
            clean_text = date_text.lower().replace('1er', '1').replace('1 er', '1')
            
            # Parse date: "Du  1-01-2026  au  17-12-2025" -> use start date
            # Allow 1 or 2 digits for day/month
            date_match = re.search(r'du\s+(\d{1,2})-(\d{1,2})-(\d{4})', clean_text)
            if date_match:
                day, month, year = date_match.groups()
                date_str = f"{year}{month.zfill(2)}{day.zfill(2)}"
            else:
                # Try French text format: Du [jeudi] 1 janvier 2026
                # Handles optional day name (jeudi) and optional spaces
                date_match_text = re.search(r'du\s+(?:[a-z\.]+\s+)?(\d+)\s+([a-zéû]+)\s+(\d{4})', clean_text)
                if date_match_text:
                    day, month_name, year = date_match_text.groups()
                    months = {
                        'janvier': '01', 'février': '02', 'mars': '03', 'avril': '04',
                        'mai': '05', 'juin': '06', 'juillet': '07', 'août': '08',
                        'septembre': '09', 'octobre': '10', 'novembre': '11', 'décembre': '12',
                        'jan': '01', 'feb': '02', 'mar': '03', 'apr': '04', 'may': '05', 'jun': '06',
                        'jul': '07', 'aug': '08', 'sep': '09', 'oct': '10', 'nov': '11', 'dec': '12'
                    }
                    month = months.get(month_name, '01')
                    date_str = f"{year}{month}{day.zfill(2)}"
                else:
                    date_str = f"week{week}"
            
            logger.info(f"Downloading flyer week {week} (from: {date_text})")
            logger.info(f"  Date: {date_str}\n")
            
            # Download all pages for this week
            return self._download_week_pages(week, date_str)

        except Exception as e:
            logger.error(f"Error processing flyer: {e}")
            return None
    
    def _download_week_pages(self, week: str, date_str: str):
        """Download all pages for a specific week and create single PDF.
        Returns created filename or None."""
        base_url = f"https://circulaires.com/d/marche-adonis/{week}/ado-"

        page_num = 1
        images = []
        max_page = 20  # Adonis historically has up to 16 pages, scan up to 20

        # Download all pages — server returns HTML for missing pages, not 404
        while page_num <= max_page:
            page_url = f"{base_url}{page_num:02d}.jpg"

            try:
                response = self.session.get(page_url, timeout=15)

                if response.status_code != 200:
                    page_num += 1
                    continue

                jpeg_bytes = _to_jpeg_bytes(response.content)
                if not jpeg_bytes:
                    page_num += 1
                    continue
                images.append(jpeg_bytes)
                file_size_kb = len(response.content) / 1024
                logger.info(f"  ✓ Page {page_num}: {file_size_kb:.1f} KB")

                page_num += 1

            except Exception as e:
                logger.warning(f"  Error downloading page {page_num}: {e}")
                page_num += 1
        
        # Create single PDF with all pages
        if images:
            return save_pdf(images, "adonis", date_str)
        else:
            logger.error(f"  Failed to download any pages for week {week}\n")
            return None
    
def main():
    """Main entry point"""
    logger.info("=" * 60)
    logger.info("Multi-Retailer Flyer Downloader - circulaires.com")
    logger.info("=" * 60 + "\n")

    # Wait for network (handles Mac wake-from-sleep scenario)
    test_session = requests.Session()
    test_session.headers.update({
        'User-Agent': 'Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36'
    })
    _wait_for_network(test_session)

    # Download Adonis
    downloader = AdonisDownloader()
    downloader.download()
    
    # Download Maxi
    downloader = MaxiDownloader()
    downloader.download()
    
    # Download IGA
    downloader = IgaDownloader()
    downloader.download()
    
    # Download Metro
    downloader = MetroDownloader()
    downloader.download()
    
    # Download Super C
    downloader = SupercDownloader()
    downloader.download()
    
    # Download Provigo
    downloader = ProvigoDownloader()
    downloader.download()
    
    logger.info("=" * 60)
    logger.info("Download complete!")
    logger.info(f"Files saved to: {FLYERS_DIR}/")
    logger.info("=" * 60)


if __name__ == "__main__":
    main()
