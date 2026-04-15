import asyncio
from random import randint
from PIL import Image
import requests
from dotenv import load_dotenv
import os
from time import sleep
import json

# Load variables from .env
load_dotenv()
HF_TOKEN = os.getenv("HuggingFaceAPIKey")

# Set API URL and headers
API_URL = "https://api-inference.huggingface.co/models/stabilityai/stable-diffusion-xl-base-1.0"
headers = {"Authorization": f"Bearer {HF_TOKEN}"}

# Ensure the Data folder exists
if not os.path.exists("Data"):
    os.makedirs("Data")

def open_images(prompt):
    folder_path = "Data"
    # Clean the prompt for filename compatibility
    clean_prompt = prompt.replace(" ", "_").replace("?", "").replace(":", "")
    
    for i in range(1, 5):
        jpg_file = f"{clean_prompt}{i}.jpg"
        image_path = os.path.join(folder_path, jpg_file)

        try:
            if os.path.exists(image_path):
                img = Image.open(image_path)
                print(f"Opening image: {image_path}")
                img.show()
                sleep(1)
            else:
                print(f"File not found: {image_path}")
        except Exception as e:
            print(f"Unable to open {image_path}: {e}")

async def query(payload):
    """ Sends the request to Hugging Face and returns raw bytes """
    try:
        # Use asyncio.to_thread because requests is synchronous
        response = await asyncio.to_thread(requests.post, API_URL, headers=headers, json=payload)
        
        # If model is loading, Hugging Face returns a 503; we should wait
        if response.status_code == 503:
            print("Model is loading... waiting 10 seconds.")
            sleep(10)
            return await query(payload)
            
        response.raise_for_status()
        return response.content  # This is the raw image binary
    except Exception as e:
        print(f"Error querying API: {e}")
        return None

async def generate_images(prompt: str):
    tasks = []
    clean_prompt = prompt.replace(" ", "_").replace("?", "").replace(":", "")

    print(f"Generating 4 images for: {prompt}...")
    
    for i in range(4):
        seed = randint(0, 1000000)
        payload = {
            "inputs": f"{prompt}, quality=4k, sharpness=maximum, Ultra High details, high resolution, seed={seed}",
            "parameters": {"target_size": {"width": 1024, "height": 1024}}
        }
        task = asyncio.create_task(query(payload))
        tasks.append(task)

    responses = await asyncio.gather(*tasks)

    for i, response_content in enumerate(responses):
        if response_content:
            try:
                # FIX: We save the binary content directly, no need for JSON loads or Base64
                file_path = os.path.join("Data", f"{clean_prompt}{i + 1}.jpg")
                with open(file_path, "wb") as f:
                    f.write(response_content)
                print(f"Saved: {file_path}")
            except Exception as e:
                print(f"Error saving image {i + 1}: {e}")

def GenerateImages(prompt: str):
    asyncio.run(generate_images(prompt))
    open_images(prompt)

# Main execution loop
print("Waiting for image generation requests...")
while True:
    try:
        data_file = r"Frontend\Files\ImageGeneration.data"
        
        if os.path.exists(data_file):
            with open(data_file, "r") as f:
                data = f.read().strip()

            if "," in data:
                prompt, status = data.split(",")
                status = status.strip().lower()

                if status == "true":
                    print(f"Request Received: {prompt}")
                    GenerateImages(prompt=prompt)

                    # Reset the file so it doesn't loop forever
                    with open(data_file, "w") as f:
                        f.write("False, False")
                    print("Task completed. Waiting for next request...")
        
        sleep(1) # Check the file every 1 second

    except Exception as e:
        # Never leave an 'except' empty; at least print the error
        print(f"Loop Error: {e}")
        sleep(2)