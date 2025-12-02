"""Ingest screenshots into vector store."""
# Import json for handling JSON data
import json
# Import sys for command line arguments and exit codes
import sys
# Import Path for file path handling
from pathlib import Path
# Import typing for type hints
from typing import List, Dict
# Import tqdm for progress bars
from tqdm import tqdm
# Import vector store for adding documents
from core.vector_store import vector_store
# Import screenshot analyzer for analyzing images
from services.screenshot_analyzer import screenshot_analyzer
# Import logger utility
from utils.logger import get_logger

# Get logger instance for this module
logger = get_logger(__name__)


# Function to ingest screenshots into vector store
def ingest_screenshots(screenshots_dir: str = "data/screenshots") -> Dict[str, any]:
    """
    Ingest screenshots into ChromaDB vector store.
    
    Args:
        screenshots_dir: Directory containing screenshots
        
    Returns:
        Ingestion statistics
    """
    # Log the start of ingestion process
    logger.info("Starting screenshot ingestion")
    
    # Create Path object for the screenshots directory
    screenshots_path = Path(screenshots_dir)
    # Check if the directory exists
    if not screenshots_path.exists():
        # Log error if directory not found
        logger.error(f"Screenshots directory not found: {screenshots_dir}")
        # Return failure result
        return {"success": False, "count": 0}
    
    # Define list of image file extensions to search for
    image_extensions = ["*.png", "*.jpg", "*.jpeg"]
    # Initialize empty list to store found image files
    image_files = []
    # Search for each image extension
    for ext in image_extensions:
        # Add matching files to the list
        image_files.extend(screenshots_path.glob(ext))
    
    # Check if any image files were found
    if not image_files:
        # Log warning if no images found
        logger.warning(f"No screenshots found in {screenshots_dir}")
        # Return failure result
        return {"success": False, "count": 0}
    
    # Log the number of screenshots found
    logger.info(f"Found {len(image_files)} screenshots to process")
    
    # Initialize empty lists to collect documents and metadata
    documents = []
    metadatas = []
    ids = []
    
    # Process each screenshot with progress bar
    for idx, image_path in enumerate(tqdm(image_files, desc="Analyzing screenshots")):
        # Try to process the image
        try:
            # Extract page name from filename (remove underscores, title case)
            page_name = image_path.stem.replace("_", " ").title()
            
            # Log processing of this image
            logger.debug(f"Analyzing {image_path.name}")
            # Analyze the screenshot and get description
            description = screenshot_analyzer.describe_page(
                str(image_path),
                page_name=page_name
            )
            
            # Extract UI elements from the screenshot
            ui_elements = screenshot_analyzer.extract_ui_elements(str(image_path))
            
            # Identify possible user actions from the screenshot
            actions = screenshot_analyzer.identify_page_actions(str(image_path))
            
            # Combine all information into a single document
            document = f"""Page: {page_name}
            
Description:
{description}

UI Elements:
{ui_elements['ui_elements']}

User Actions:
{actions['actions']}

Image Path: {image_path}
"""
            
            # Add document to documents list
            documents.append(document)
            # Add metadata to metadata list
            metadatas.append({
                "page_name": page_name,
                "image_path": str(image_path),
                "filename": image_path.name,
                "type": "screenshot"
            })
            # Add document ID to IDs list
            ids.append(f"screenshot_{idx}")
            
        # Handle errors processing the image
        except Exception as e:
            # Log error and continue with next image
            logger.error(f"Error processing {image_path.name}: {e}")
            continue
    
    # Check if any documents were collected
    if documents:
        # Log the number of documents being added
        logger.info(f"Adding {len(documents)} screenshots to vector store")
        # Add documents to the vector store
        success = vector_store.add_documents(
            collection_name="screenshots",
            documents=documents,
            metadatas=metadatas,
            ids=ids
        )
        
        # Check if ingestion was successful
        if success:
            # Log success message
            logger.info(f"Successfully ingested {len(documents)} screenshots")
            # Return success result with count
            return {
                "success": True,
                "count": len(documents),
                "collection": "screenshots"
            }
    
    # Return failure if no documents were processed
    return {"success": False, "count": 0}


# Check if script is run directly
if __name__ == "__main__":
    # Get screenshots directory from command line argument or use default
    screenshots_dir = sys.argv[1] if len(sys.argv) > 1 else "data/screenshots"
    # Call ingestion function
    results = ingest_screenshots(screenshots_dir)
    
    # Print results summary
    print(f"\n{'='*50}")
    print(f"Screenshot Ingestion Results")
    print(f"{'='*50}")
    # Print success status
    print(f"Success: {results['success']}")
    # Print number of screenshots ingested
    print(f"Screenshots ingested: {results.get('count', 0)}")
    print(f"{'='*50}\n")
