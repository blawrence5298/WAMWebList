import os
import sys
import time
import glob
import json
import requests
from selenium import webdriver
from selenium.webdriver.chrome.options import Options
from selenium.webdriver.common.by import By
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC

ROUTEBOOK_URL = "https://calcats.org/WmRoutebook"
INSPECTION_HISTORY_URL = "https://calcats.org/WmInspectionHistory"
LOGIN_URL_FRAGMENT = "Account/Login"
MAX_WAIT_SECONDS = 300

class CalcatsScraper:
    def __init__(self, exe_dir):
        self.exe_dir = exe_dir
        self.profile_dir = os.path.join(exe_dir, "Scraping Experiments", "chrome_profile")
        self.download_dir = os.path.join(exe_dir, "downloads")

    def create_driver(self, headless: bool) -> webdriver.Chrome:
        import subprocess
        from selenium.webdriver.chrome.service import Service
        
        options = Options()

        # Persistent profile for cookies/cache
        options.add_argument(f"--user-data-dir={self.profile_dir}")
        options.add_argument("--profile-directory=Default")

        if headless:
            options.add_argument("--headless=new")

        # Common stability flags
        options.add_argument("--disable-gpu")
        options.add_argument("--no-sandbox")
        options.add_argument("--disable-dev-shm-usage")
        options.add_argument("--window-size=1920,1080")

        # Suppress password-breach warnings and configure downloads
        options.add_experimental_option("prefs", {
            "credentials_enable_service": False,
            "profile.password_manager_enabled": False,
            "profile.password_manager_leak_detection": False,
            "download.default_directory": self.download_dir,
            "download.prompt_for_download": False,
            "download.directory_upgrade": True,
        })
        options.add_argument("--disable-notifications")
        options.add_experimental_option("excludeSwitches", ["enable-automation"])

        service = Service()
        service.creation_flags = subprocess.CREATE_NO_WINDOW

        driver = webdriver.Chrome(service=service, options=options)
        return driver

    def wait_for_download(self, existing_files, timeout=60):
        end_time = time.time() + timeout
        while time.time() < end_time:
            xlsx_files = set(glob.glob(os.path.join(self.download_dir, "*.xlsx")))
            crdownload_files = glob.glob(os.path.join(self.download_dir, "*.crdownload"))
            new_files = xlsx_files - existing_files
            if new_files and not crdownload_files:
                return max(new_files, key=os.path.getmtime)
            time.sleep(1)
        return None

    def authenticate(self, driver):
        print("Launching headless Chrome to check session...")
        driver.get(ROUTEBOOK_URL)
        time.sleep(3)
        current_url = driver.current_url

        if LOGIN_URL_FRAGMENT in current_url:
            print("Redirected to login page. Closing headless browser...")
            driver.quit()

            print("Relaunching in headful mode for manual login...")
            driver = self.create_driver(headless=False)
            driver.get(ROUTEBOOK_URL)
            time.sleep(2)

            print("\nPlease log in using the browser window.")
            print(f"Waiting up to {MAX_WAIT_SECONDS // 60} minutes...\n")

            try:
                WebDriverWait(driver, MAX_WAIT_SECONDS).until(
                    lambda d: LOGIN_URL_FRAGMENT not in d.current_url
                )
            except Exception:
                print("[ERROR] Timed out waiting for login. Exiting.")
                driver.quit()
                sys.exit(1)

            print("Login successful! Switching to headless mode for scraping...")
            driver.quit()
            driver = self.create_driver(headless=True)
        else:
            print("Already authenticated - no login needed!")

        return driver

    def perform_export(self, driver, url, button_xpath, label):
        print(f"Navigating to {label} and exporting...")
        driver.get(url)
        time.sleep(3)

        os.makedirs(self.download_dir, exist_ok=True)
        existing_files = set(glob.glob(os.path.join(self.download_dir, "*.xlsx")))

        export_btn = WebDriverWait(driver, 15).until(
            EC.element_to_be_clickable((By.XPATH, button_xpath))
        )
        export_btn.click()
        print(f"Export button clicked for {label}! Waiting for download...")

        downloaded_file = self.wait_for_download(existing_files, timeout=60)
        if downloaded_file is None:
            raise Exception(f"{label} download timed out.")

        print(f"Downloaded: {os.path.basename(downloaded_file)}")
        return downloaded_file

    def scrape_location_serials(self, session, account_number):
        """
        Fetch serial numbers for ALL device categories found at a location.
        Returns a list of dicts with Manufacturer, Model, SerialNumber, and DeviceType.
        """
        all_devices = []
        headers = {
            "X-Requested-With": "XMLHttpRequest",
            "Accept": "application/json, text/javascript, */*; q=0.01",
        }
        try:
            # First attempt: Use the account number exactly as provided
            resp1 = session.post(
                "https://calcats.org/BusinessLocationDevice/FindLocationByAccountNumber", 
                headers=headers, json={"accountNumber": str(account_number)}
            )
            data1 = resp1.json()
            
            loc_id = None
            # Check if found
            if isinstance(data1, dict) and data1.get('Success') and data1.get('Data'):
                loc_id = data1['Data'].get('LocationId')
            elif isinstance(data1, list) and len(data1) > 0:
                loc_id = data1[0].get('LocationId')

            if not loc_id:
                return []

            form_headers = headers.copy()
            form_headers["Content-Type"] = "application/x-www-form-urlencoded; charset=UTF-8"
            resp2 = session.post(
                "https://calcats.org/BusinessLocationDevice/GetLocationDeviceTypes", 
                headers=form_headers, data={"locationId": loc_id}
            )
            data2 = resp2.json()
            if not isinstance(data2, list) or len(data2) == 0:
                return []
                
            for item in data2:
                dev_type_name = str(item.get('DeviceTypeName', '')).strip()
                type_id = item.get('LocationDeviceTypeId')
                
                # Check if the entire Category is inactive
                category_inactive = (
                    item.get('Inactive') is True or 
                    item.get('Status') == 'Inactive' or
                    item.get('IsActive') is False or
                    item.get('Active') is False or
                    item.get('DeviceTypeActive') is False
                )
                
                resp3 = session.post(
                    "https://calcats.org/BusinessLocationDevice/GetDevices",
                    headers=form_headers, data={"locationDeviceTypeId": type_id}
                )
                if resp3.status_code == 200:
                    data3 = resp3.json()
                    if isinstance(data3, list):
                        for dev in data3:
                            # Use a robust check for device-level inactivity
                            device_inactive = (
                                dev.get('Inactive') is True or 
                                dev.get('Status') == 'Inactive' or
                                dev.get('IsActive') is False or
                                dev.get('Active') is False
                            )
                            
                            # Device is effectively inactive if the Category is or the Device is
                            is_inactive = category_inactive or device_inactive
                            if is_inactive:
                                print(f"  [SCRAPER] Flagging {dev.get('SerialNumber')} as INACTIVE (Category: {category_inactive}, Device: {device_inactive})")
                                
                            all_devices.append({
                                "Manufacturer": dev.get("Manufacturer") or dev.get("ManufacturerName") or "",
                                "Model": dev.get("Model") or "",
                                "SerialNumber": dev.get("SerialNumber") or "",
                                "DeviceType": dev_type_name.upper(),
                                "Inactive": category_inactive or device_inactive
                            })
        except Exception as e:
            print(f"Error scraping serials for {account_number}: {e}")
        return all_devices

def run_auto_export(exe_dir):
    scraper = CalcatsScraper(exe_dir)
    os.makedirs(scraper.download_dir, exist_ok=True)
    driver = scraper.create_driver(headless=True)
    
    try:
        driver = scraper.authenticate(driver)
        
        # Routebook export
        rb_file = scraper.perform_export(
            driver, 
            ROUTEBOOK_URL, 
            '//*[@id="routebook-export-button"]', 
            'Routebook'
        )
        
        # Inspection History export
        ih_file = scraper.perform_export(
            driver, 
            INSPECTION_HISTORY_URL, 
            '//*[@id="inspections-export-button"]', 
            'Inspection History'
        )
        
        return {
            "success": True,
            "routebook": rb_file,
            "inspection_history": ih_file
        }
    except Exception as e:
        print(f"Error during export: {str(e)}")
        return {
            "success": False,
            "error": str(e)
        }
    finally:
        driver.quit()

def run_serial_scraper(exe_dir, target_accounts):
    scraper = CalcatsScraper(exe_dir)
    print(f"Starting serial scraper for {len(target_accounts)} accounts...")
    
    driver = scraper.create_driver(headless=True)
    try:
        driver = scraper.authenticate(driver)
        session = requests.Session()
        for cookie in driver.get_cookies():
            session.cookies.set(cookie['name'], cookie['value'], domain=cookie.get('domain', 'calcats.org'))
        
        results = {}
        total = len(target_accounts)
        for i, acct in enumerate(target_accounts):
            devices = scraper.scrape_location_serials(session, acct)
            if devices:
                results[acct] = devices
            
            # Yield progress as JSON string for streaming
            yield json.dumps({"current": i + 1, "total": total, "account": acct}) + "\n"
            time.sleep(0.1)
        
        yield json.dumps({"success": True, "data": results}) + "\n"
    except Exception as e:
        yield json.dumps({"success": False, "error": str(e)}) + "\n"
    finally:
        driver.quit()

if __name__ == "__main__":
    import os
    # Example usage:
    # for update in run_serial_scraper(os.getcwd(), ["12345"]):
    #     print(update)
    result = run_auto_export(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    print(result)
