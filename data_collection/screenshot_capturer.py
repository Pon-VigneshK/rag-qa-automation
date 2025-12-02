"""Screenshot capture automation for OpenMRS demo site."""
# Import Selenium webdriver for browser automation
from selenium import webdriver
# Import By for locating elements
from selenium.webdriver.common.by import By
# Import WebDriverWait for explicit waits
from selenium.webdriver.support.ui import WebDriverWait
# Import expected_conditions for wait conditions
from selenium.webdriver.support import expected_conditions as EC
# Import Chrome Service for managing ChromeDriver
from selenium.webdriver.chrome.service import Service
# Import Chrome Options for browser configuration
from selenium.webdriver.chrome.options import Options
# Import pathlib for path handling
from pathlib import Path
# Import time for sleep delays
import time
# Import typing for type hints
from typing import List, Dict
# Import settings configuration
from config.settings import settings
# Import logger utility
from utils.logger import get_logger

# Get logger instance for this module
logger = get_logger(__name__)


# Define ScreenshotCapturer class for automated screenshot capture
class ScreenshotCapturer:
    """Automated screenshot capture for web applications."""
    
    # Initialize the screenshot capturer
    def __init__(self, headless: bool = True):
        """
        Initialize screenshot capturer with Selenium.
        
        Args:
            headless: Whether to run browser in headless mode
        """
        # Set whether browser runs in headless mode (no GUI)
        self.headless = headless
        # Create Path for screenshots directory
        self.screenshots_dir = Path("data/screenshots")
        # Create screenshots directory if it doesn't exist
        self.screenshots_dir.mkdir(parents=True, exist_ok=True)
        # Initialize driver variable
        self.driver = None
        
        # Log initialization
        logger.info("Initialized ScreenshotCapturer")
    
    # Set up Selenium WebDriver
    def setup_driver(self):
        """Set up Selenium WebDriver."""
        # Try to initialize WebDriver
        try:
            # Create Chrome options object
            chrome_options = Options()
            # Run in headless mode if specified
            if self.headless:
                chrome_options.add_argument("--headless")
            # Disable sandbox for Docker/Linux environments
            chrome_options.add_argument("--no-sandbox")
            # Disable shared memory usage
            chrome_options.add_argument("--disable-dev-shm-usage")
            # Set window size for consistent screenshots
            chrome_options.add_argument("--window-size=1920,1080")
            # Disable GPU acceleration
            chrome_options.add_argument("--disable-gpu")
            
            # Initialize Chrome WebDriver with options
            self.driver = webdriver.Chrome(options=chrome_options)
            # Log successful initialization
            logger.info("WebDriver initialized successfully")
            
        # Handle errors during initialization
        except Exception as e:
            # Log error
            logger.error(f"Error initializing WebDriver: {e}")
            # Re-raise exception
            raise
    
    # Close the WebDriver
    def close_driver(self):
        """Close WebDriver."""
        # Check if driver is initialized
        if self.driver:
            # Quit the driver (close browser)
            self.driver.quit()
            # Log closure
            logger.info("WebDriver closed")
    
    # Capture a screenshot of a specific URL
    def capture_screenshot(
        self,
        url: str,  # URL to capture
        filename: str,  # Output filename
        wait_time: int = 3  # Seconds to wait for page load
    ) -> str:
        """
        Capture screenshot of a URL.
        
        Args:
            url: URL to capture
            filename: Output filename
            wait_time: Seconds to wait for page load
            
        Returns:
            Path to saved screenshot
        """
        # Try to capture screenshot
        try:
            # Log which screenshot is being captured
            logger.info(f"Capturing screenshot: {filename}")
            
            # Navigate to the URL
            self.driver.get(url)
            # Wait for page to load
            time.sleep(wait_time)
            
            # Create full path for the screenshot file
            screenshot_path = self.screenshots_dir / filename
            # Save screenshot to file
            self.driver.save_screenshot(str(screenshot_path))
            
            # Log successful capture
            logger.info(f"Screenshot saved: {screenshot_path}")
            # Return the path to the saved screenshot
            return str(screenshot_path)
            
        # Handle errors during capture
        except Exception as e:
            # Log error
            logger.error(f"Error capturing screenshot {filename}: {e}")
            # Return None on failure
            return None
    
    # Capture multiple screenshots from OpenMRS demo site
    def capture_openmrs_screenshots(self, max_pages: int = 20) -> List[Dict[str, str]]:
        """
        Capture screenshots from OpenMRS demo site.
        
        Args:
            max_pages: Maximum number of pages to capture
            
        Returns:
            List of captured screenshot metadata
        """
        # Log start of OpenMRS capture
        logger.info("Starting OpenMRS screenshot capture")
        
        # Initialize WebDriver
        self.setup_driver()
        # Initialize empty list for screenshots metadata
        screenshots = []
        
        # Try to capture screenshots
        try:
            # Get base URL from settings
            base_url = settings.openmrs_demo_url
            # Get username from settings
            username = settings.openmrs_username
            # Get password from settings
            password = settings.openmrs_password
            
            # Define pages to capture with descriptions
            pages_to_capture = [
                {"name": "login_page", "url": base_url, "description": "Login page"},
                {"name": "home_dashboard", "url": f"{base_url}/index.htm", "description": "Home dashboard"},
                {"name": "find_patient", "url": f"{base_url}/findPatient.htm", "description": "Find patient"},
                {"name": "patient_registration", "url": f"{base_url}/admin/patients/newPatient.form", "description": "Patient registration form"},
                {"name": "patient_dashboard", "url": f"{base_url}/patientDashboard.form", "description": "Patient dashboard"},
                {"name": "visit_page", "url": f"{base_url}/visits/visits.page", "description": "Visits page"},
                {"name": "admin_page", "url": f"{base_url}/admin", "description": "Administration page"},
                {"name": "system_administration", "url": f"{base_url}/admin/index.htm", "description": "System administration"},
            ]
            
            # Capture login page first
            logger.info("Capturing login page")
            # Call capture function for login page
            login_screenshot = self.capture_screenshot(
                base_url,
                "01_login_page.png",
                wait_time=3
            )
            
            # If screenshot was successful, add to results
            if login_screenshot:
                # Add screenshot metadata to list
                screenshots.append({
                    "name": "login_page",
                    "path": login_screenshot,
                    "url": base_url,
                    "description": "OpenMRS login page"
                })
            
            # Note: OpenMRS demo may require actual login
            # For this POC, we'll capture what we can access
            # You can extend this with actual login automation
            
            # Log completion
            logger.info(f"Captured {len(screenshots)} screenshots from OpenMRS")
            
        # Handle errors during capture
        except Exception as e:
            # Log error
            logger.error(f"Error during OpenMRS capture: {e}")
            
        # Always close the driver in finally block
        finally:
            # Close the WebDriver
            self.close_driver()
        
        # Return list of captured screenshots
        return screenshots
    
    # Capture screenshots from a list of URLs
    def capture_from_urls(self, urls: List[Dict[str, str]]) -> List[Dict[str, str]]:
        """
        Capture screenshots from a list of URLs.
        
        Args:
            urls: List of {"url": str, "name": str, "description": str}
            
        Returns:
            List of captured screenshots
        """
        # Log number of URLs to capture
        logger.info(f"Capturing screenshots for {len(urls)} URLs")
        
        # Initialize WebDriver
        self.setup_driver()
        # Initialize empty list for screenshots metadata
        screenshots = []
        
        # Try to capture screenshots
        try:
            # Iterate through URLs with index
            for idx, url_info in enumerate(urls):
                # Format filename with index and name
                filename = f"{idx+1:02d}_{url_info['name']}.png"
                # Capture screenshot for this URL
                screenshot_path = self.capture_screenshot(
                    url_info['url'],
                    filename,
                    wait_time=url_info.get('wait_time', 3)
                )
                
                # If screenshot was successful, add to results
                if screenshot_path:
                    # Add screenshot metadata to list
                    screenshots.append({
                        "name": url_info['name'],
                        "path": screenshot_path,
                        "url": url_info['url'],
                        "description": url_info.get('description', '')
                    })
        
        # Always close the driver in finally block
        finally:
            # Close the WebDriver
            self.close_driver()
        
        # Return list of captured screenshots
        return screenshots


# Standalone function for command-line usage
def capture_openmrs_demo():
    """Capture OpenMRS demo screenshots."""
    # Create ScreenshotCapturer instance in headless mode
    capturer = ScreenshotCapturer(headless=True)
    # Capture OpenMRS screenshots
    screenshots = capturer.capture_openmrs_screenshots()
    
    # Log total number of screenshots captured
    logger.info(f"Total screenshots captured: {len(screenshots)}")
    # Log details of each screenshot
    for screenshot in screenshots:
        logger.info(f"  - {screenshot['name']}: {screenshot['path']}")
    
    # Return list of screenshots
    return screenshots


# Check if script is run directly
if __name__ == "__main__":
    # Call function to capture OpenMRS demo
    capture_openmrs_demo()
