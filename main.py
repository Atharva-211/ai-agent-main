import os
import sys
import time
import random
import pyautogui
from smolagents import CodeAgent, tool
from smolagents.models import InferenceClientModel
from helium import start_chrome, write, press, click, wait_until, S, find_all, hover
from selenium.webdriver.common.action_chains import ActionChains
from helium import S, find_all, click


image_count = 0
browser = None  

ALL_PROMPTS = [
    "give me a Indian human face with mild acne features", 
    "One more"
]

@tool
def generate_image(prompt: str, repeat_count: int = 1) -> str:
    """
    Generate multiple images on Gemini and download them.

    Args:
        prompt (str): The text prompt to generate the image (e.g. “Left Profile”).
        repeat_count (int): Number of times to repeat the generation process.

    Returns:
        str: A success message confirming the image downloads.
    """
    global image_count, browser

    if browser is None:
        browser = start_chrome("https://gemini.google.com", headless=False)
        time.sleep(60)  

    for i in range(repeat_count):
        print(f"\n--- Generating {i+1}/{repeat_count} for prompt: {prompt!r} ---")
        for selector in (
            S('div.ql-editor[aria-label="Enter a prompt here"]'),
            S('div.ql-editor.textarea.new-input-ui'),
            S('div[contenteditable="true"][role="textbox"]'),
            S('div.ql-editor'),
            S('[data-placeholder*="Enter a prompt"]'),
        ):
            try:
                click(selector); time.sleep(1)
                break
            except:
                continue
        else:
            pyautogui.click(x=500, y=300); time.sleep(1)

        press(prompt)
        pyautogui.press('enter')
        time.sleep(40)

        success = _download_generated_image(i+1)
        if success:
            image_count += 1
            print(f"Downloaded image #{image_count}")
        else:
            print(f"Failed to download iteration {i+1}")

        if i < repeat_count - 1:
            time.sleep(5)

    return f"Done {repeat_count} gen(s). Total downloads: {image_count}."

def _download_generated_image(iteration: int) -> bool:
    """
    Hover over the latest generated <img> via Selenium ActionChains,
    then click its download button.
    """
    global browser

    try:
        helium_imgs = find_all(S('img'))
        if not helium_imgs:
            print(" No <img> elements found.")
            return False
        webelem = helium_imgs[-1].web_element

        browser.execute_script("arguments[0].scrollIntoView({block: 'center'});", webelem)

        ActionChains(browser).move_to_element(webelem).perform()
        time.sleep(1)  

        for sel in (
            S('button[data-test-id="download-generated-image-button"]'),
            S('button[aria-label="Download full size image"]'),
            S('button.generated-image-button'),
            S('button.on-hover-button'),
            S('button[mattooltip="Download full size"]'),
            S('button[aria-label*="Download"]'),
        ):
            try:
                click(sel)
                return True
            except Exception:
                continue

        print("Hover succeeded but no download button found.")
        return False

    except Exception as e:
        print(f" _download_generated_image error: {e}")
        return False


def main():
    hf_token = os.getenv("HUGGINGFACEHUB_API_TOKEN") or input("Enter your hf_ token: ").strip()
    if not hf_token.startswith("hf_"):
        print("❌ Invalid token."); sys.exit(1)

    try:
        count = int(input("Enter number of images to generate: ").strip())
        if count < 1:
            raise ValueError
    except ValueError:
        print(" That's not a valid positive integer."); return

    prompts = [ALL_PROMPTS[0]] + random.choices(ALL_PROMPTS[1:], k=count-1)

    model = InferenceClientModel("Qwen/Qwen2.5-Coder-32B-Instruct", token=hf_token)
    agent = CodeAgent(tools=[generate_image], model=model, stream_outputs=True)

    for idx, p in enumerate(prompts, start=1):
        print(f"\n>>> Running prompt {idx}/{count}: {p!r}")
        result = agent.run(f"Generate 1 image with the prompt: {p}")
        print("Agent result:", result)

if __name__ == "__main__":
    main()
