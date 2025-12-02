"""Image processing utilities."""
# Import PIL (Pillow) Image for image manipulation
from PIL import Image
# Import base64 for encoding/decoding images
import base64
# Import io for in-memory byte streams
import io
# Import Path for path handling
from pathlib import Path
# Import Union for type hints allowing multiple types
from typing import Union, Tuple, Optional


# Function to resize images while maintaining aspect ratio
def resize_image(
    image_path: Union[str, Path],  # Path to image file
    max_size: Tuple[int, int] = (1024, 1024),  # Maximum width and height
    maintain_aspect: bool = True  # Whether to maintain aspect ratio
) -> Image.Image:  # Returns PIL Image object
    """
    Resize image to fit within max_size while optionally maintaining aspect ratio.
    
    Args:
        image_path: Path to the image file
        max_size: Maximum (width, height)
        maintain_aspect: Whether to maintain aspect ratio
        
    Returns:
        Resized PIL Image
    """
    # Open the image file using PIL
    img = Image.open(image_path)
    
    # Check if we should maintain aspect ratio
    if maintain_aspect:
        # Resize while maintaining aspect ratio (thumbnail method)
        img.thumbnail(max_size, Image.Resampling.LANCZOS)
    else:
        # Resize to exact dimensions (will distort if aspect ratio doesn't match)
        img = img.resize(max_size, Image.Resampling.LANCZOS)
    
    # Return the resized image
    return img


# Function to compress image to reduce file size
def compress_image(
    image: Union[Image.Image, str, Path],  # PIL Image or path to image
    quality: int = 85,  # Compression quality (1-100)
    format: str = "JPEG"  # Output format (JPEG, PNG, WEBP)
) -> bytes:  # Returns compressed image as bytes
    """
    Compress image to reduce file size.
    
    Args:
        image: PIL Image or path to image
        quality: Compression quality (1-100)
        format: Output format (JPEG, PNG, WEBP)
        
    Returns:
        Compressed image as bytes
    """
    # If image is a path string or Path object, open it
    if isinstance(image, (str, Path)):
        image = Image.open(image)
    
    # Convert RGBA to RGB for JPEG format (JPEG doesn't support transparency)
    if format == "JPEG" and image.mode in ("RGBA", "LA", "P"):
        # Create new RGB image with white background
        rgb_image = Image.new("RGB", image.size, (255, 255, 255))
        # Paste the original image onto the white background using alpha channel as mask
        rgb_image.paste(image, mask=image.split()[-1] if image.mode == "RGBA" else None)
        # Use the converted RGB image
        image = rgb_image
    
    # Create in-memory byte stream
    buffer = io.BytesIO()
    # Save image to buffer with specified format and quality
    image.save(buffer, format=format, quality=quality, optimize=True)
    # Return the bytes
    return buffer.getvalue()


# Function to convert image to base64 string for API calls
def image_to_base64(image_path: Union[str, Path], resize: Optional[Tuple[int, int]] = None) -> str:
    """
    Convert image to base64 string for API calls.
    
    Args:
        image_path: Path to the image
        resize: Optional (width, height) to resize before encoding
        
    Returns:
        Base64 encoded string
    """
    # Check if image should be resized
    if resize:
        # Resize image first
        img = resize_image(image_path, max_size=resize)
        # Compress the resized image
        img_bytes = compress_image(img)
    else:
        # Read image bytes directly from file
        with open(image_path, "rb") as f:
            img_bytes = f.read()
    
    # Encode bytes to base64 string and return
    return base64.b64encode(img_bytes).decode("utf-8")


# Function to convert base64 string back to PIL Image
def base64_to_image(base64_string: str) -> Image.Image:
    """
    Convert base64 string to PIL Image.
    
    Args:
        base64_string: Base64 encoded image
        
    Returns:
        PIL Image
    """
    # Decode base64 string to bytes
    img_bytes = base64.b64decode(base64_string)
    # Open image from bytes using PIL
    return Image.open(io.BytesIO(img_bytes))


# Function to extract metadata from image file
def get_image_metadata(image_path: Union[str, Path]) -> dict:
    """
    Extract image metadata.
    
    Args:
        image_path: Path to the image
        
    Returns:
        Dictionary with metadata (size, format, mode, etc.)
    """
    # Open the image file
    img = Image.open(image_path)
    # Create Path object for file information
    path = Path(image_path)
    
    # Return metadata dictionary
    return {
        "filename": path.name,  # Filename only
        "size_bytes": path.stat().st_size,  # File size in bytes
        "width": img.width,  # Image width in pixels
        "height": img.height,  # Image height in pixels
        "format": img.format,  # Image format (PNG, JPEG, etc.)
        "mode": img.mode,  # Image mode (RGB, RGBA, etc.)
        "is_animated": getattr(img, "is_animated", False),  # Whether image has multiple frames
    }


# Function to save PIL Image to file
def save_image(image: Image.Image, output_path: Union[str, Path], quality: int = 95):
    """
    Save PIL Image to file.
    
    Args:
        image: PIL Image
        output_path: Output file path
        quality: Save quality (1-100)
    """
    # Convert output path to Path object
    output_path = Path(output_path)
    # Create parent directories if they don't exist
    output_path.parent.mkdir(parents=True, exist_ok=True)
    
    # Determine image format from file extension
    format = output_path.suffix.upper().replace(".", "")
    # Convert JPG to JPEG (PIL requires JPEG)
    if format == "JPG":
        format = "JPEG"
    
    # Convert RGBA to RGB for JPEG format
    if format == "JPEG" and image.mode in ("RGBA", "LA", "P"):
        # Create new RGB image with white background
        rgb_image = Image.new("RGB", image.size, (255, 255, 255))
        # Paste the original image with alpha channel as mask
        rgb_image.paste(image, mask=image.split()[-1] if image.mode == "RGBA" else None)
        # Use converted image
        image = rgb_image
    
    # Save the image to the specified path with format and quality
    image.save(output_path, format=format, quality=quality, optimize=True)
