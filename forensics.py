import cv2
import numpy as np
from PIL import Image, ImageChops, ImageEnhance
import os

def perform_ela(image_path: str, quality: int = 90) -> Image.Image:
    """
    Generates an Error Level Analysis (ELA) image.
    
    1. Save the original image at a specific JPEG quality.
    2. Load it back and find the difference between the original and compressed version.
    3. Enhance the difference (brightness) to make it visible to the human eye/AI model.
    """
    original = Image.open(image_path).convert('RGB')
    
    # 1. Save as a temporary compressed image
    temp_filename = "temp_ela.jpg"
    original.save(temp_filename, 'JPEG', quality=quality)
    
    # 2. Open the compressed image
    compressed = Image.open(temp_filename).convert('RGB')
    
    # 3. Calculate the difference (Absolute difference)
    ela_image = ImageChops.difference(original, compressed)
    
    # 4. Enhance brightness to make artifacts visible
    extrema = ela_image.getextrema()
    max_diff = max([ex[1] for ex in extrema])
    if max_diff == 0:
        max_diff = 1
    scale = 255.0 / max_diff
    
    ela_image = ImageEnhance.Brightness(ela_image).enhance(scale)
    
    # Cleanup
    os.remove(temp_filename)
    
    return ela_image

def detect_resolution_mismatch(image_path: str):
    """
    Simple check for sharp edge transitions which might indicate 
    digital text overlays on a scanned document.
    """
    img = cv2.imread(image_path, 0) # Grayscale
    
    # Calculate gradients (edges)
    sobelx = cv2.Sobel(img, cv2.CV_64F, 1, 0, ksize=5)
    sobely = cv2.Sobel(img, cv2.CV_64F, 0, 1, ksize=5)
    gradient_magnitude = np.sqrt(sobelx**2 + sobely**2)
    
    # High frequency noise analysis logic would go here
    # For a hackathon, returning the gradient map stats is often enough
    return np.mean(gradient_magnitude), np.std(gradient_magnitude)