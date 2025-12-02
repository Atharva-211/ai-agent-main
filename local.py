import os,time,random
from selenium import webdriver
from selenium.webdriver.common.by import By
from selenium.webdriver.common.keys import Keys
from selenium.webdriver.chrome.service import Service
from selenium.webdriver.common.action_chains import ActionChains
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
from selenium.common.exceptions import StaleElementReferenceException,NoSuchElementException,TimeoutException
from webdriver_manager.chrome import ChromeDriverManager

DOWNLOAD_DIR = os.path.abspath("gemini_downloads")
os.makedirs(DOWNLOAD_DIR, exist_ok=True)
GEMINI_URL = "https://gemini.google.com"

ALL_PROMPTS = [
    "generate an image of Indian face person with acne, photorealistic, natural lighting",
    "left profile: young adult woman, mild acne, Fitzpatrick type IV",
    "frontal: young adult man, moderate acne, Fitzpatrick type IV, studio lighting"
]

def start_driver():
    opts = webdriver.ChromeOptions()
    prefs = {"download.default_directory": DOWNLOAD_DIR,"download.prompt_for_download": False,"download.directory_upgrade": True,"safebrowsing.enabled": True,"safebrowsing.disable_download_protection": True}
    opts.add_experimental_option("prefs", prefs)
    opts.add_experimental_option("excludeSwitches", ["enable-automation"])
    opts.add_experimental_option("useAutomationExtension", False)
    driver = webdriver.Chrome(service=Service(ChromeDriverManager().install()), options=opts)
    driver.maximize_window()
    return driver

def find_prompt_input(driver, timeout=15):
    candidates = [
        (By.CSS_SELECTOR, 'div.ql-editor[aria-label="Enter a prompt here"]'),
        (By.CSS_SELECTOR, 'div[contenteditable="true"][role="textbox"]'),
        (By.CSS_SELECTOR, 'div.ql-editor'),
        (By.CSS_SELECTOR, '[data-placeholder*="Enter a prompt"]'),
        (By.CSS_SELECTOR, 'textarea[aria-label*="prompt"]'),
    ]
    for by, sel in candidates:
        try:
            return WebDriverWait(driver, timeout).until(EC.element_to_be_clickable((by, sel)))
        except Exception:
            continue
    raise RuntimeError("Prompt input not found - update selectors.")

def submit_prompt(driver, prompt):
    inp = find_prompt_input(driver)
    driver.execute_script("arguments[0].scrollIntoView(true);", inp)
    ActionChains(driver).move_to_element(inp).click(inp).perform()
    time.sleep(0.2)
    try:
        inp.send_keys(Keys.CONTROL, "a")
    except Exception:
        pass
    inp.send_keys(Keys.BACKSPACE)
    time.sleep(0.1)
    inp.send_keys(prompt)
    inp.send_keys(Keys.ENTER)

def _refresh_element(driver, old_elem):
    try:
        src = old_elem.get_attribute("src")
    except StaleElementReferenceException:
        src = None
    if src:
        imgs = driver.find_elements(By.TAG_NAME, "img")
        for im in reversed(imgs):
            try:
                if im.get_attribute("src") == src:
                    return im
            except Exception:
                continue
    imgs = driver.find_elements(By.TAG_NAME, "img")
    for im in reversed(imgs):
        try:
            if (im.size.get("width", 0) >= 48) or (im.size.get("height", 0) >= 48):
                return im
        except Exception:
            continue
    return None

def wait_for_image_element(driver, known_srcs, timeout=60, poll=1):
    end = time.time() + timeout
    while time.time() < end:
        imgs = driver.find_elements(By.TAG_NAME, "img")
        candidate = None
        for im in reversed(imgs):
            try:
                src = im.get_attribute("src")
                w = im.size.get("width", 0)
                h = im.size.get("height", 0)
                if src and (w >= 48 or h >= 48) and src not in known_srcs:
                    candidate = im
                    break
            except StaleElementReferenceException:
                continue
            except Exception:
                continue
        if candidate:
            try:
                candidate.get_attribute("src")
                return candidate
            except StaleElementReferenceException:
                refreshed = _refresh_element(driver, candidate)
                if refreshed:
                    return refreshed
        time.sleep(poll)
    return None

def find_download_button_near(driver, img_elem, timeout=8):
    try:
        img_box = img_elem.rect
    except StaleElementReferenceException:
        img_elem = _refresh_element(driver, img_elem)
        if img_elem is None:
            return None
        try:
            img_box = img_elem.rect
        except StaleElementReferenceException:
            return None
    try:
        ActionChains(driver).move_to_element(img_elem).perform()
        time.sleep(0.5)
    except StaleElementReferenceException:
        img_elem = _refresh_element(driver, img_elem)
        if img_elem is None:
            return None
        try:
            ActionChains(driver).move_to_element(img_elem).perform()
            time.sleep(0.5)
        except Exception:
            pass
    except Exception:
        pass
    try:
        buttons = driver.find_elements(By.XPATH, "//button")
    except Exception:
        buttons = []
    ix = img_box['x'] + img_box['width'] / 2
    iy = img_box['y'] + img_box['height'] / 2
    def proximity(btn):
        try:
            r = btn.rect
            cx = r['x'] + r['width'] / 2
            cy = r['y'] + r['height'] / 2
            return abs(cx - ix) + abs(cy - iy)
        except StaleElementReferenceException:
            return 1e9
        except Exception:
            return 1e9
    good = []
    for b in buttons:
        try:
            if not b.is_displayed():
                continue
            text = (b.get_attribute("aria-label") or "") + " " + (b.text or "")
            if "download" in text.lower() or "full size" in text.lower() or "save" in text.lower():
                good.append((proximity(b), b))
        except StaleElementReferenceException:
            continue
        except Exception:
            continue
    good.sort(key=lambda x: x[0])
    if good:
        btn = good[0][1]
        try:
            WebDriverWait(driver, 4).until(EC.element_to_be_clickable((By.XPATH, "//button")))
        except Exception:
            pass
        return btn
    fallbacks = [
        'button[data-test-id="download-generated-image-button"]',
        'button[aria-label="Download full size image"]',
        'button.generated-image-button',
        'button.on-hover-button',
        'button[mattooltip*="Download"]',
        'button[aria-label*="Download"]',
    ]
    for sel in fallbacks:
        try:
            b = driver.find_element(By.CSS_SELECTOR, sel)
            if b.is_displayed():
                return b
        except (NoSuchElementException, StaleElementReferenceException):
            continue
    return None

def wait_for_new_file(before_set, timeout=60, poll=0.5):
    end = time.time() + timeout
    while time.time() < end:
        now = set(os.listdir(DOWNLOAD_DIR))
        diff = now - before_set
        if diff:
            newest = max(diff, key=lambda x: os.path.getctime(os.path.join(DOWNLOAD_DIR, x)))
            return os.path.join(DOWNLOAD_DIR, newest)
        time.sleep(poll)
    return None

def main():
    try:
        total = int(input("Enter number of images to generate: ").strip())
        if total < 1:
            print("Need positive integer"); return
    except Exception:
        print("Invalid number"); return
    if len(ALL_PROMPTS) < 2:
        raise RuntimeError("ALL_PROMPTS must contain at least 2 prompts")
    prompt_sequence = [ALL_PROMPTS[0]] + random.choices(ALL_PROMPTS[1:], k=total-1)
    driver = start_driver()
    driver.get(GEMINI_URL)
    print("Open browser - you have 60s to sign in if needed.")
    time.sleep(60)
    downloaded = 0
    known_srcs = set()
    iter_no = 0
    try:
        while downloaded < total:
            iter_no += 1
            attempts = 0
            success_this_iter = False
            current_prompt = prompt_sequence[downloaded]
            while attempts < 3 and not success_this_iter:
                attempts += 1
                try:
                    print(f"Iteration {iter_no} attempt {attempts}: generating image {downloaded+1}/{total}")
                    print("Using prompt:", current_prompt)
                    submit_prompt(driver, current_prompt)
                    time.sleep(1)
                    img_elem = wait_for_image_element(driver, known_srcs, timeout=80, poll=2)
                    if img_elem is None:
                        print("No new image element detected - retrying")
                        continue
                    try:
                        src = img_elem.get_attribute("src")
                        if src:
                            known_srcs.add(src)
                    except Exception:
                        src = None
                    btn = find_download_button_near(driver, img_elem)
                    if not btn:
                        print("Download button not found near image - retrying")
                        continue
                    before = set(os.listdir(DOWNLOAD_DIR))
                    try:
                        btn.click()
                    except Exception:
                        try:
                            driver.execute_script("arguments[0].click();", btn)
                        except Exception as e:
                            print("Click failed:", e)
                            continue
                    file_path = wait_for_new_file(before, timeout=60)
                    if file_path:
                        print("Downloaded file:", file_path)
                        downloaded += 1
                        success_this_iter = True
                    else:
                        print("No file appeared within timeout after clicking download - retrying")
                        continue
                except Exception as e:
                    print("Iteration exception:", e)
                    time.sleep(1)
            if not success_this_iter:
                print("Failed this iteration after retries - moving on")
                downloaded += 1
            time.sleep(2 + (iter_no % 3))
        print(f"Done: downloaded {downloaded} images to {DOWNLOAD_DIR}")
    finally:
        try:
            driver.quit()
        except Exception:
            pass

if __name__ == "__main__":
    main()
