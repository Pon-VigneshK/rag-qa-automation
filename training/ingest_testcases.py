"""Ingest test cases into vector store."""
# Import json for parsing JSON files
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
# Import logger utility
from utils.logger import get_logger

# Get logger instance for this module
logger = get_logger(__name__)


# Function to ingest test cases from JSON files into vector store
def ingest_test_cases(test_cases_dir: str = "data/test_cases") -> Dict[str, any]:
    """
    Ingest test cases into ChromaDB vector store.
    
    Args:
        test_cases_dir: Directory containing test case files
        
    Returns:
        Ingestion statistics
    """
    # Log the start of ingestion process
    logger.info("Starting test case ingestion")
    
    # Create Path object for the test cases directory
    test_cases_path = Path(test_cases_dir)
    # Check if the directory exists
    if not test_cases_path.exists():
        # Log error if directory not found
        logger.error(f"Test cases directory not found: {test_cases_dir}")
        # Return failure result
        return {"success": False, "count": 0}
    
    # Find all JSON files in the directory
    json_files = list(test_cases_path.glob("*.json"))
    
    # Check if any JSON files were found
    if not json_files:
        # Log warning if no files found
        logger.warning(f"No test case files found in {test_cases_dir}")
        # Return failure result
        return {"success": False, "count": 0}
    
    # Log the number of files found
    logger.info(f"Found {len(json_files)} test case files")
    
    # Initialize empty lists to collect all documents and metadata
    all_documents = []
    all_metadatas = []
    all_ids = []
    
    # Process each JSON file
    for json_file in json_files:
        # Try to parse the JSON file
        try:
            # Open and read the JSON file
            with open(json_file, 'r', encoding='utf-8') as f:
                # Parse JSON content
                data = json.load(f)
            
            # Extract list of test cases from the JSON
            test_cases = data.get('test_cases', [])
            # Log the number of test cases found in this file
            logger.info(f"Processing {len(test_cases)} test cases from {json_file.name}")
            
            # Iterate through each test case with progress bar
            for tc in tqdm(test_cases, desc=f"Processing {json_file.name}"):
                # Format the test steps as a numbered list
                steps_text = "\n".join([f"{i+1}. {step}" for i, step in enumerate(tc.get('steps', []))])
                
                # Create formatted document text from test case data
                document = f"""Test Case ID: {tc.get('id')}
Title: {tc.get('title')}
Feature: {tc.get('feature')}
Priority: {tc.get('priority')}
Type: {tc.get('type')}

Preconditions:
{tc.get('preconditions')}

Test Steps:
{steps_text}

Expected Result:
{tc.get('expected_result')}

Test Data:
{json.dumps(tc.get('test_data', {}), indent=2)}
"""
                
                # Add document to documents list
                all_documents.append(document)
                # Add metadata to metadata list
                all_metadatas.append({
                    "test_case_id": tc.get('id'),
                    "title": tc.get('title'),
                    "feature": tc.get('feature'),
                    "priority": tc.get('priority'),
                    "type": tc.get('type'),
                    "source_file": json_file.name
                })
                # Add test case ID to IDs list
                all_ids.append(tc.get('id'))
                
        # Handle errors parsing the JSON file
        except Exception as e:
            # Log error and continue with next file
            logger.error(f"Error processing {json_file.name}: {e}")
            continue
    
    # Check if any documents were collected
    if all_documents:
        # Log the number of documents being added
        logger.info(f"Adding {len(all_documents)} test cases to vector store")
        # Add documents to the vector store
        success = vector_store.add_documents(
            collection_name="test_cases",
            documents=all_documents,
            metadatas=all_metadatas,
            ids=all_ids
        )
        
        # Check if ingestion was successful
        if success:
            # Log success message
            logger.info(f"Successfully ingested {len(all_documents)} test cases")
            # Return success result with count
            return {
                "success": True,
                "count": len(all_documents),
                "collection": "test_cases"
            }
    
    # Return failure if no documents were processed
    return {"success": False, "count": 0}


# Check if script is run directly
if __name__ == "__main__":
    # Get test cases directory from command line argument or use default
    test_cases_dir = sys.argv[1] if len(sys.argv) > 1 else "data/test_cases"
    # Call ingestion function
    results = ingest_test_cases(test_cases_dir)
    
    # Print results summary
    print(f"\n{'='*50}")
    print(f"Test Case Ingestion Results")
    print(f"{'='*50}")
    # Print success status
    print(f"Success: {results['success']}")
    # Print number of test cases ingested
    print(f"Test cases ingested: {results.get('count', 0)}")
    print(f"{'='*50}\n")
