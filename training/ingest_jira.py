"""Ingest Jira tickets into vector store."""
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


# Function to ingest Jira tickets from JSON files into vector store
def ingest_jira_tickets(jira_dir: str = "data/jira_tickets") -> Dict[str, any]:
    """
    Ingest Jira tickets into ChromaDB vector store.
    
    Args:
        jira_dir: Directory containing Jira ticket files
        
    Returns:
        Ingestion statistics
    """
    # Log the start of ingestion process
    logger.info("Starting Jira ticket ingestion")
    
    # Create Path object for the Jira directory
    jira_path = Path(jira_dir)
    # Check if the directory exists
    if not jira_path.exists():
        # Log error if directory not found
        logger.error(f"Jira tickets directory not found: {jira_dir}")
        # Return failure result
        return {"success": False, "count": 0}
    
    # Find all JSON files in the directory
    json_files = list(jira_path.glob("*.json"))
    
    # Check if any JSON files were found
    if not json_files:
        # Log warning if no files found
        logger.warning(f"No Jira ticket files found in {jira_dir}")
        # Return failure result
        return {"success": False, "count": 0}
    
    # Log the number of files found
    logger.info(f"Found {len(json_files)} Jira ticket files")
    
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
            
            # Extract list of Jira tickets from the JSON
            tickets = data.get('jira_tickets', [])
            # Log the number of tickets found in this file
            logger.info(f"Processing {len(tickets)} Jira tickets from {json_file.name}")
            
            # Iterate through each ticket with progress bar
            for ticket in tqdm(tickets, desc=f"Processing {json_file.name}"):
                # Format the steps to reproduce as a numbered list
                steps_text = "\n".join([f"{i+1}. {step}" for i, step in enumerate(ticket.get('steps_to_reproduce', []))])
                
                # Create formatted document text from ticket data
                document = f"""Jira ID: {ticket.get('id')}
Type: {ticket.get('type')}
Summary: {ticket.get('summary')}
Priority: {ticket.get('priority')}
Status: {ticket.get('status')}
Component: {ticket.get('component')}
Severity: {ticket.get('severity')}

Description:
{ticket.get('description')}

Steps to Reproduce:
{steps_text}

Expected Behavior:
{ticket.get('expected_behavior', 'N/A')}

Actual Behavior:
{ticket.get('actual_behavior', 'N/A')}

Affected Version: {ticket.get('affected_version', 'N/A')}
Fix Version: {ticket.get('fix_version', 'N/A')}

Root Cause:
{ticket.get('root_cause', 'Not analyzed')}
"""
                
                # Add document to documents list
                all_documents.append(document)
                # Add metadata to metadata list
                all_metadatas.append({
                    "jira_id": ticket.get('id'),
                    "type": ticket.get('type'),
                    "summary": ticket.get('summary'),
                    "priority": ticket.get('priority'),
                    "status": ticket.get('status'),
                    "component": ticket.get('component'),
                    "severity": ticket.get('severity'),
                    "source_file": json_file.name
                })
                # Add ticket ID to IDs list
                all_ids.append(ticket.get('id'))
                
        # Handle errors parsing the JSON file
        except Exception as e:
            # Log error and continue with next file
            logger.error(f"Error processing {json_file.name}: {e}")
            continue
    
    # Check if any documents were collected
    if all_documents:
        # Log the number of documents being added
        logger.info(f"Adding {len(all_documents)} Jira tickets to vector store")
        # Add documents to the vector store
        success = vector_store.add_documents(
            collection_name="jira_tickets",
            documents=all_documents,
            metadatas=all_metadatas,
            ids=all_ids
        )
        
        # Check if ingestion was successful
        if success:
            # Log success message
            logger.info(f"Successfully ingested {len(all_documents)} Jira tickets")
            # Return success result with count
            return {
                "success": True,
                "count": len(all_documents),
                "collection": "jira_tickets"
            }
    
    # Return failure if no documents were processed
    return {"success": False, "count": 0}


# Check if script is run directly
if __name__ == "__main__":
    # Get Jira directory from command line argument or use default
    jira_dir = sys.argv[1] if len(sys.argv) > 1 else "data/jira_tickets"
    # Call ingestion function
    results = ingest_jira_tickets(jira_dir)
    
    # Print results summary
    print(f"\n{'='*50}")
    print(f"Jira Ticket Ingestion Results")
    print(f"{'='*50}")
    # Print success status
    print(f"Success: {results['success']}")
    # Print number of tickets ingested
    print(f"Jira tickets ingested: {results.get('count', 0)}")
    print(f"{'='*50}\n")
