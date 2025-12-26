#!/usr/bin/env python3
"""
Script pour télécharger les circulaires depuis circulaires.com

Télécharge toutes les pages de chaque circulaire et crée un PDF par semaine
Détaillants supportés: Adonis, Maxi
"""

import logging
import requests
from pathlib import Path
from datetime import datetime
import re
from bs4 import BeautifulSoup
from PIL import Image
from io import BytesIO

logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')
logger = logging.getLogger(__name__)

# Create flyers directory
FLYERS_DIR = Path("data/flyers")
FLYERS_DIR.mkdir(parents=True, exist_ok=True)


def file_exists(retailer_name, date_str):
    """Check if a flyer PDF already exists for this retailer and date"""
    pdf_filename = f"{retailer_name}_{date_str}.pdf"
    pdf_path = FLYERS_DIR / pdf_filename
    return pdf_path.exists()


def save_pdf(images, retailer_name, date_str):
    """Save images as PDF, only if file doesn't exist"""
    if not images:
        return False
    
    if file_exists(retailer_name, date_str):
        logger.info(f"  ℹ File already exists: {retailer_name}_{date_str}.pdf (skipped)\n")
        return False
    
    pdf_filename = f"{retailer_name}_{date_str}.pdf"
    pdf_path = FLYERS_DIR / pdf_filename
    
    images[0].save(pdf_path, 'PDF', save_all=True, append_images=images[1:])
    logger.info(f"  ✓ Created PDF: {pdf_filename} ({len(images)} pages)\n")
    return True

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
    
    def download(self):
        """Download Maxi flyers"""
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
                return
            
            # Convert to sorted list
            page_data = [(num, flyer, href) for num, (flyer, href) in sorted(page_dict.items())]
            num_pages = len(page_data)
            
            logger.info(f"Found {num_pages} pages\n")
            
            # Download all pages
            self._download_pages(page_data)
        
        except Exception as e:
            logger.error(f"Error: {e}")
    
    def _download_pages(self, page_data):
        """Download all pages"""
        images = []
        
        for page_num, flyer, href in page_data:
            # Get the page with the full-size image
            page_url = f"https://www.circulaires.com{href}"
            
            try:
                resp = self.session.get(page_url, timeout=15)
                soup = BeautifulSoup(resp.text, 'html.parser')
                
                # Find the main image (contains /maxi/circulaire/index.do in src)
                img_tag = None
                for img in soup.find_all('img'):
                    src = img.get('src', '')
                    if '/maxi/circulaire/index.do' in src:
                        img_tag = img
                        break
                
                if img_tag:
                    img_src = img_tag.get('src', '')
                    img_url = f"https://www.circulaires.com{img_src}" if img_src.startswith('/') else img_src
                    
                    # Download image
                    img_resp = self.session.get(img_url, timeout=15)
                    
                    if img_resp.status_code == 200:
                        try:
                            image = Image.open(BytesIO(img_resp.content))
                            image = self._normalize_image(image)
                            images.append(image)
                            
                            file_size_kb = len(img_resp.content) / 1024
                            logger.info(f"  ✓ Page {page_num}: {file_size_kb:.1f} KB")
                        except Exception as e:
                            logger.warning(f"  ✗ Page {page_num}: Could not process image - {e}")
            
            except Exception as e:
                logger.debug(f"  Error downloading page {page_num}: {e}")
        
        # Create PDF with all pages
        if images:
            # Extract date from page
            date_str = self._get_date()
            save_pdf(images, "maxi", date_str)
    
    def _get_date(self):
        """Extract date from Maxi page"""
        try:
            resp = self.session.get(MAXI_URL, timeout=15)
            text = resp.text
            # Look for date pattern "du ... au ..."
            match = re.search(r'du\s+(\w+)\s+(\d+)\s+\w+\s+au\s+(\w+)\s+(\d+)\s+(\w+)\s+(\d{4})', text, re.IGNORECASE)
            if match:
                # Extract year and month
                year = match.group(6)
                # Get last month from pattern
                date_text = re.search(r'Valide du.*?(\d+)\s+(\w+)\s+au\s+(\w+)\s+(\d+)\s+(\w+)\s+(\d{4})', text)
                if date_text:
                    start_day = date_text.group(1)
                    end_month_name = date_text.group(5)
                    year = date_text.group(6)
                    
                    # Map month names to numbers
                    months = {
                        'janvier': '01', 'février': '02', 'mars': '03', 'avril': '04',
                        'mai': '05', 'juin': '06', 'juillet': '07', 'août': '08',
                        'septembre': '09', 'octobre': '10', 'novembre': '11', 'décembre': '12'
                    }
                    
                    month = months.get(end_month_name.lower(), '12')
                    return f"{year}{month}{start_day.zfill(2)}"
        except:
            pass
        
        return datetime.now().strftime("%Y%m%d")
    
    def _normalize_image(self, image):
        """Convert image to RGB format"""
        if image.mode == 'RGBA':
            rgb_image = Image.new('RGB', image.size, (255, 255, 255))
            rgb_image.paste(image, mask=image.split()[3])
            return rgb_image
        elif image.mode != 'RGB':
            return image.convert('RGB')
        return image


class IgaDownloader:
    """Download all pages of IGA flyers from circulaires.com"""
    
    def __init__(self):
        self.session = requests.Session()
        self.session.headers.update({
            'User-Agent': 'Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36'
        })
    
    def download(self):
        """Download IGA flyers"""
        logger.info("Processing IGA...")
        
        try:
            logger.info(f"Fetching circulaire: {IGA_URL}\n")
            resp = self.session.get(IGA_URL, timeout=15)
            resp.raise_for_status()
            
            soup = BeautifulSoup(resp.text, 'html.parser')
            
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
                            # Only add if not already present (avoid duplicates)
                            if page_num not in page_dict:
                                page_dict[page_num] = (flyer, href)
                        except:
                            pass
            
            if not page_dict:
                logger.warning("No pages found for IGA")
                return
            
            # Convert to sorted list
            page_data = [(num, flyer, href) for num, (flyer, href) in sorted(page_dict.items())]
            num_pages = len(page_data)
            
            logger.info(f"Found {num_pages} pages\n")
            
            # Download all pages
            self._download_pages(page_data)
        
        except Exception as e:
            logger.error(f"Error: {e}")
    
    def _download_pages(self, page_data):
        """Download all pages"""
        images = []
        
        for page_num, flyer, href in page_data:
            # Get the page with the full-size image
            page_url = f"https://www.circulaires.com{href}"
            
            try:
                resp = self.session.get(page_url, timeout=15)
                soup = BeautifulSoup(resp.text, 'html.parser')
                
                # Find the main image (contains /supermarche-iga/circulaire/index.do in src)
                img_tag = None
                for img in soup.find_all('img'):
                    src = img.get('src', '')
                    if '/supermarche-iga/circulaire/index.do' in src:
                        img_tag = img
                        break
                
                if img_tag:
                    img_src = img_tag.get('src', '')
                    img_url = f"https://www.circulaires.com{img_src}" if img_src.startswith('/') else img_src
                    
                    # Download image
                    img_resp = self.session.get(img_url, timeout=15)
                    
                    if img_resp.status_code == 200:
                        try:
                            image = Image.open(BytesIO(img_resp.content))
                            image = self._normalize_image(image)
                            images.append(image)
                            
                            file_size_kb = len(img_resp.content) / 1024
                            logger.info(f"  ✓ Page {page_num}: {file_size_kb:.1f} KB")
                        except Exception as e:
                            logger.warning(f"  ✗ Page {page_num}: Could not process image - {e}")
            
            except Exception as e:
                logger.debug(f"  Error downloading page {page_num}: {e}")
        
        # Create PDF with all pages
        if images:
            # Extract date from page
            date_str = self._get_date()
            save_pdf(images, "iga", date_str)
    
    def _get_date(self):
        """Extract date from IGA page"""
        try:
            resp = self.session.get(IGA_URL, timeout=15)
            text = resp.text
            # Look for date pattern
            date_text = re.search(r'Valide du.*?(\d+)\s+(\w+)\s+au\s+(\w+)\s+(\d+)\s+(\w+)\s+(\d{4})', text)
            if date_text:
                start_day = date_text.group(1)
                end_month_name = date_text.group(5)
                year = date_text.group(6)
                
                # Map month names to numbers
                months = {
                    'janvier': '01', 'février': '02', 'mars': '03', 'avril': '04',
                    'mai': '05', 'juin': '06', 'juillet': '07', 'août': '08',
                    'septembre': '09', 'octobre': '10', 'novembre': '11', 'décembre': '12'
                }
                
                month = months.get(end_month_name.lower(), '12')
                return f"{year}{month}{start_day.zfill(2)}"
        except:
            pass
        
        return datetime.now().strftime("%Y%m%d")
    
    def _normalize_image(self, image):
        """Convert image to RGB format"""
        if image.mode == 'RGBA':
            rgb_image = Image.new('RGB', image.size, (255, 255, 255))
            rgb_image.paste(image, mask=image.split()[3])
            return rgb_image
        elif image.mode != 'RGB':
            return image.convert('RGB')
        return image


class MetroDownloader:
    """Download all pages of Metro flyers from circulaires.com"""
    
    def __init__(self):
        self.session = requests.Session()
        self.session.headers.update({
            'User-Agent': 'Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36'
        })
    
    def download(self):
        """Download Metro flyers"""
        logger.info("Processing METRO...")
        
        try:
            logger.info(f"Fetching circulaire: {METRO_URL}\n")
            resp = self.session.get(METRO_URL, timeout=15)
            resp.raise_for_status()
            
            soup = BeautifulSoup(resp.text, 'html.parser')
            
            # Step 1: Find the current week's flyer link (contains sttr=)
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
                resp = self.session.get(flyer_url, timeout=15)
                soup = BeautifulSoup(resp.text, 'html.parser')
            else:
                logger.warning("Could not find specific flyer URL, trying to parse main page directly...")

            # Extract page links and flyer codes - use dict to avoid duplicates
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
                            # Only add if not already present (avoid duplicates)
                            if page_num not in page_dict:
                                page_dict[page_num] = (flyer, href)
                        except:
                            pass
            
            if not page_dict:
                logger.warning("No pages found for Metro")
                return
            
            # Convert to sorted list
            page_data = [(num, flyer, href) for num, (flyer, href) in sorted(page_dict.items())]
            num_pages = len(page_data)
            
            logger.info(f"Found {num_pages} pages\n")
            
            # Download all pages
            self._download_pages(page_data)
        
        except Exception as e:
            logger.error(f"Error: {e}")
    
    def _download_pages(self, page_data):
        """Download all pages"""
        images = []
        
        for page_num, flyer, href in page_data:
            # Get the page with the full-size image
            page_url = f"https://www.circulaires.com{href}"
            
            try:
                resp = self.session.get(page_url, timeout=15)
                soup = BeautifulSoup(resp.text, 'html.parser')
                
                # Find the main image (contains /metro/circulaire/index.do in src)
                img_tag = None
                for img in soup.find_all('img'):
                    src = img.get('src', '')
                    if '/metro/circulaire/index.do' in src:
                        img_tag = img
                        break
                
                if img_tag:
                    img_src = img_tag.get('src', '')
                    img_url = f"https://www.circulaires.com{img_src}" if img_src.startswith('/') else img_src
                    
                    # Download image
                    img_resp = self.session.get(img_url, timeout=15)
                    
                    if img_resp.status_code == 200:
                        try:
                            image = Image.open(BytesIO(img_resp.content))
                            image = self._normalize_image(image)
                            images.append(image)
                            
                            file_size_kb = len(img_resp.content) / 1024
                            logger.info(f"  ✓ Page {page_num}: {file_size_kb:.1f} KB")
                        except Exception as e:
                            logger.warning(f"  ✗ Page {page_num}: Could not process image - {e}")
            
            except Exception as e:
                logger.debug(f"  Error downloading page {page_num}: {e}")
        
        # Create PDF with all pages
        if images:
            # Extract date from page
            date_str = self._get_date()
            save_pdf(images, "metro", date_str)
    
    def _get_date(self):
        """Extract date from Metro page"""
        try:
            resp = self.session.get(METRO_URL, timeout=15)
            text = resp.text
            # Look for date pattern
            date_text = re.search(r'Valide du.*?(\d+)\s+(\w+)\s+au\s+(\w+)\s+(\d+)\s+(\w+)\s+(\d{4})', text)
            if date_text:
                start_day = date_text.group(1)
                end_month_name = date_text.group(5)
                year = date_text.group(6)
                
                # Map month names to numbers
                months = {
                    'janvier': '01', 'février': '02', 'mars': '03', 'avril': '04',
                    'mai': '05', 'juin': '06', 'juillet': '07', 'août': '08',
                    'septembre': '09', 'octobre': '10', 'novembre': '11', 'décembre': '12'
                }
                
                month = months.get(end_month_name.lower(), '12')
                return f"{year}{month}{start_day.zfill(2)}"
        except:
            pass
        
        return datetime.now().strftime("%Y%m%d")
    
    def _normalize_image(self, image):
        """Convert image to RGB format"""
        if image.mode == 'RGBA':
            rgb_image = Image.new('RGB', image.size, (255, 255, 255))
            rgb_image.paste(image, mask=image.split()[3])
            return rgb_image
        elif image.mode != 'RGB':
            return image.convert('RGB')
        return image


class SupercDownloader:
    """Download all pages of Super C flyers from circulaires.com"""
    
    def __init__(self):
        self.session = requests.Session()
        self.session.headers.update({
            'User-Agent': 'Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36'
        })
    
    def download(self):
        """Download Super C flyers"""
        logger.info("Processing SUPER C...")
        
        try:
            logger.info(f"Fetching circulaire: {SUPERC_URL}\n")
            resp = self.session.get(SUPERC_URL, timeout=15)
            resp.raise_for_status()
            
            soup = BeautifulSoup(resp.text, 'html.parser')
            
            # Step 1: Find the current week's flyer link (contains sttr=)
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
                resp = self.session.get(flyer_url, timeout=15)
                soup = BeautifulSoup(resp.text, 'html.parser')
            else:
                logger.warning("Could not find specific flyer URL, trying to parse main page directly...")

            # Extract page links and flyer codes - use dict to avoid duplicates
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
                            # Only add if not already present (avoid duplicates)
                            if page_num not in page_dict:
                                page_dict[page_num] = (flyer, href)
                        except:
                            pass
            
            if not page_dict:
                logger.warning("No pages found for Super C")
                return
            
            # Convert to sorted list
            page_data = [(num, flyer, href) for num, (flyer, href) in sorted(page_dict.items())]
            num_pages = len(page_data)
            
            logger.info(f"Found {num_pages} pages\n")
            
            # Download all pages
            self._download_pages(page_data)
        
        except Exception as e:
            logger.error(f"Error: {e}")
    
    def _download_pages(self, page_data):
        """Download all pages"""
        images = []
        
        for page_num, flyer, href in page_data:
            # Get the page with the full-size image
            page_url = f"https://www.circulaires.com{href}"
            
            try:
                resp = self.session.get(page_url, timeout=15)
                soup = BeautifulSoup(resp.text, 'html.parser')
                
                # Find the main image (contains /superc/circulaire/index.do in src)
                img_tag = None
                for img in soup.find_all('img'):
                    src = img.get('src', '')
                    if '/superc/circulaire/index.do' in src:
                        img_tag = img
                        break
                
                if img_tag:
                    img_src = img_tag.get('src', '')
                    img_url = f"https://www.circulaires.com{img_src}" if img_src.startswith('/') else img_src
                    
                    # Download image
                    img_resp = self.session.get(img_url, timeout=15)
                    
                    if img_resp.status_code == 200:
                        try:
                            image = Image.open(BytesIO(img_resp.content))
                            image = self._normalize_image(image)
                            images.append(image)
                            
                            file_size_kb = len(img_resp.content) / 1024
                            logger.info(f"  ✓ Page {page_num}: {file_size_kb:.1f} KB")
                        except Exception as e:
                            logger.warning(f"  ✗ Page {page_num}: Could not process image - {e}")
            
            except Exception as e:
                logger.debug(f"  Error downloading page {page_num}: {e}")
        
        # Create PDF with all pages
        if images:
            # Extract date from page
            date_str = self._get_date()
            save_pdf(images, "superc", date_str)
    
    def _get_date(self):
        """Extract date from Super C page"""
        try:
            resp = self.session.get(SUPERC_URL, timeout=15)
            text = resp.text
            # Look for date pattern
            date_text = re.search(r'Valide du.*?(\d+)\s+(\w+)\s+au\s+(\w+)\s+(\d+)\s+(\w+)\s+(\d{4})', text)
            if date_text:
                start_day = date_text.group(1)
                end_month_name = date_text.group(5)
                year = date_text.group(6)
                
                # Map month names to numbers
                months = {
                    'janvier': '01', 'février': '02', 'mars': '03', 'avril': '04',
                    'mai': '05', 'juin': '06', 'juillet': '07', 'août': '08',
                    'septembre': '09', 'octobre': '10', 'novembre': '11', 'décembre': '12'
                }
                
                month = months.get(end_month_name.lower(), '12')
                return f"{year}{month}{start_day.zfill(2)}"
        except:
            pass
        
        return datetime.now().strftime("%Y%m%d")
    
    def _normalize_image(self, image):
        """Convert image to RGB format"""
        if image.mode == 'RGBA':
            rgb_image = Image.new('RGB', image.size, (255, 255, 255))
            rgb_image.paste(image, mask=image.split()[3])
            return rgb_image
        elif image.mode != 'RGB':
            return image.convert('RGB')
        return image


class ProvigoDownloader:
    """Download all pages of Provigo flyers from circulaires.com"""
    
    def __init__(self):
        self.session = requests.Session()
        self.session.headers.update({
            'User-Agent': 'Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36'
        })
    
    def download(self):
        """Download Provigo flyers"""
        logger.info("Processing PROVIGO...")
        
        try:
            logger.info(f"Fetching circulaire: {PROVIGO_URL}\n")
            resp = self.session.get(PROVIGO_URL, timeout=15)
            resp.raise_for_status()
            
            soup = BeautifulSoup(resp.text, 'html.parser')
            
            # Extract page links and flyer codes - use dict to avoid duplicates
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
                            # Only add if not already present (avoid duplicates)
                            if page_num not in page_dict:
                                page_dict[page_num] = (flyer, href)
                        except:
                            pass
            
            if not page_dict:
                logger.warning("No pages found for Provigo")
                return
            
            # Convert to sorted list
            page_data = [(num, flyer, href) for num, (flyer, href) in sorted(page_dict.items())]
            num_pages = len(page_data)
            
            logger.info(f"Found {num_pages} pages\n")
            
            # Download all pages
            self._download_pages(page_data)
        
        except Exception as e:
            logger.error(f"Error: {e}")
    
    def _download_pages(self, page_data):
        """Download all pages"""
        images = []
        
        for page_num, flyer, href in page_data:
            # Get the page with the full-size image
            page_url = f"https://www.circulaires.com{href}"
            
            try:
                resp = self.session.get(page_url, timeout=15)
                soup = BeautifulSoup(resp.text, 'html.parser')
                
                # Find the main image (contains /provigo/circulaire/index.do in src)
                img_tag = None
                for img in soup.find_all('img'):
                    src = img.get('src', '')
                    if '/provigo/circulaire/index.do' in src:
                        img_tag = img
                        break
                
                if img_tag:
                    img_src = img_tag.get('src', '')
                    img_url = f"https://www.circulaires.com{img_src}" if img_src.startswith('/') else img_src
                    
                    # Download image
                    img_resp = self.session.get(img_url, timeout=15)
                    
                    if img_resp.status_code == 200:
                        try:
                            image = Image.open(BytesIO(img_resp.content))
                            image = self._normalize_image(image)
                            images.append(image)
                            
                            file_size_kb = len(img_resp.content) / 1024
                            logger.info(f"  ✓ Page {page_num}: {file_size_kb:.1f} KB")
                        except Exception as e:
                            logger.warning(f"  ✗ Page {page_num}: Could not process image - {e}")
            
            except Exception as e:
                logger.debug(f"  Error downloading page {page_num}: {e}")
        
        # Create PDF with all pages
        if images:
            # Extract date from page
            date_str = self._get_date()
            save_pdf(images, "provigo", date_str)
    
    def _get_date(self):
        """Extract date from Provigo page"""
        try:
            resp = self.session.get(PROVIGO_URL, timeout=15)
            text = resp.text
            # Look for date pattern
            date_text = re.search(r'Valide du.*?(\d+)\s+(\w+)\s+au\s+(\w+)\s+(\d+)\s+(\w+)\s+(\d{4})', text)
            if date_text:
                start_day = date_text.group(1)
                end_month_name = date_text.group(5)
                year = date_text.group(6)
                
                # Map month names to numbers
                months = {
                    'janvier': '01', 'février': '02', 'mars': '03', 'avril': '04',
                    'mai': '05', 'juin': '06', 'juillet': '07', 'août': '08',
                    'septembre': '09', 'octobre': '10', 'novembre': '11', 'décembre': '12'
                }
                
                month = months.get(end_month_name.lower(), '12')
                return f"{year}{month}{start_day.zfill(2)}"
        except:
            pass
        
        return datetime.now().strftime("%Y%m%d")
    
    def _normalize_image(self, image):
        """Convert image to RGB format"""
        if image.mode == 'RGBA':
            rgb_image = Image.new('RGB', image.size, (255, 255, 255))
            rgb_image.paste(image, mask=image.split()[3])
            return rgb_image
        elif image.mode != 'RGB':
            return image.convert('RGB')
        return image


class AdonisDownloader:
    """Download all pages of Adonis flyers from circulaires.com"""
    
    def __init__(self):
        self.session = requests.Session()
        self.session.headers.update({
            'User-Agent': 'Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36'
        })
    
    def download(self):
        """Download all Adonis flyer pages"""
        logger.info("=" * 60)
        logger.info("Adonis Flyer Downloader - circulaires.com")
        logger.info("=" * 60 + "\n")
        
        try:
            # Get flyer list with dates
            logger.info(f"Fetching flyer list: {ADONIS_URL}\n")
            resp = self.session.get(ADONIS_URL, timeout=15)
            resp.raise_for_status()
            
            soup = BeautifulSoup(resp.text, 'html.parser')
            
            # Find all flyer containers with dates
            flyer_divs = soup.find_all('div', class_='flyers')
            
            # If no flyers found, try to follow the redirect link (similar to other retailers)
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
                    # Fix BeautifulSoup parsing issue where &region becomes ®ion
                    if '®ion=' in flyer_url:
                        flyer_url = flyer_url.replace('®ion=', '&region=')
                        
                    # Force region to Montreal to avoid selection page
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
                self._download_flyer_period(flyer_div)
        
        except Exception as e:
            logger.error(f"Error: {e}")
    
    def _download_flyer_period(self, flyer_div):
        """Download all pages for a flyer period"""
        try:
            # Extract week number from img src
            img = flyer_div.find('img')
            if not img:
                return
            
            src = img.get('src', '')
            week_match = re.search(r'/(\d+)/', src)
            if not week_match:
                return
            
            week = week_match.group(1)
            
            # Extract date from fdate div
            fdate_div = flyer_div.find('div', class_='fdate')
            date_text = fdate_div.get_text(strip=True) if fdate_div else ""
            
            # Parse date: "Du  11-12-2025  au  17-12-2025" -> use start date
            date_match = re.search(r'Du\s+(\d{2})-(\d{2})-(\d{4})', date_text)
            if date_match:
                day, month, year = date_match.groups()
                date_str = f"{year}{month}{day}"
            else:
                date_str = f"week{week}"
            
            logger.info(f"Downloading flyer week {week} (from: {date_text})")
            logger.info(f"  Date: {date_str}\n")
            
            # Download all pages for this week
            self._download_week_pages(week, date_str)
        
        except Exception as e:
            logger.error(f"Error processing flyer: {e}")
    
    def _download_week_pages(self, week: str, date_str: str):
        """Download all pages for a specific week and create single PDF"""
        base_url = f"https://circulaires.com/d/marche-adonis/{week}/ado-"
        
        page_num = 1
        images = []
        
        # Download all pages as images
        while True:
            page_url = f"{base_url}{page_num:02d}.jpg"
            
            try:
                response = self.session.get(page_url, timeout=15)
                
                if response.status_code != 200:
                    break
                
                # Open image and convert to RGB
                image = Image.open(BytesIO(response.content))
                image = self._normalize_image(image)
                images.append(image)
                
                file_size_kb = len(response.content) / 1024
                logger.info(f"  ✓ Page {page_num}: {file_size_kb:.1f} KB")
                
                page_num += 1
            
            except Exception as e:
                logger.debug(f"  Error downloading page {page_num}: {e}")
                break
        
        # Create single PDF with all pages
        if images:
            save_pdf(images, "adonis", date_str)
        else:
            logger.error(f"  Failed to download any pages for week {week}\n")
    
    def _normalize_image(self, image):
        """Convert image to RGB format"""
        if image.mode == 'RGBA':
            rgb_image = Image.new('RGB', image.size, (255, 255, 255))
            rgb_image.paste(image, mask=image.split()[3])
            return rgb_image
        elif image.mode != 'RGB':
            return image.convert('RGB')
        return image


def main():
    """Main entry point"""
    logger.info("=" * 60)
    logger.info("Multi-Retailer Flyer Downloader - circulaires.com")
    logger.info("=" * 60 + "\n")
    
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
