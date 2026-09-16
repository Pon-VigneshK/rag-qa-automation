"""Training orchestration - run all ingestion pipelines."""
# Import sys for command line operations and exit codes
import sys
# Import Path for file path handling
from pathlib import Path
# Add parent directory to path to import modules
sys.path.insert(0, str(Path(__file__).parent.parent))

# Import ingestion functions for different data types
from training.ingest_screenshots import ingest_screenshots
from training.ingest_testcases import ingest_test_cases
from training.ingest_jira import ingest_jira_tickets
# Import logger utility
from utils.logger import get_logger
# Import Bedrock client to check prerequisites
from core.bedrock_client import bedrock_client
# Import settings to report the configured region
from config.settings import settings

# Get logger instance for this module
logger = get_logger(__name__)


# Function to verify all prerequisites are available
def check_prerequisites():
    """Check if all prerequisites are met."""
    # Log prerequisite check
    logger.info("Checking prerequisites...")
    
    # Check that every configured Bedrock model is reachable from this account
    model_status = bedrock_client.check_models()
    
    # If any model is missing, log detailed errors
    if not model_status["all_available"]:
        # Log error message
        logger.error(f"Not all Bedrock models are available in {settings.aws_region}!")
        # Log individual model statuses
        logger.error(f"Vision model ({bedrock_client.vision_model}): {model_status['vision']}")
        logger.error(f"Text model ({bedrock_client.text_model}): {model_status['text']}")
        logger.error(f"Embed model ({bedrock_client.embed_model}): {model_status['embed']}")
        # Surface the underlying error when the model listing itself failed
        if model_status.get("error"):
            logger.error(f"Reason: {model_status['error']}")
        # Log instructions for fixing model access
        logger.error("\nPlease check that:")
        logger.error("  1. Your AWS credentials are configured (aws sts get-caller-identity)")
        logger.error(f"  2. Model access is enabled in the Bedrock console for {settings.aws_region}")
        logger.error("  3. The model IDs in .env match what your account can invoke")
        # Return failure
        return False
    
    # Log success message
    logger.info(f"✓ All Bedrock models are available in {settings.aws_region}")
    
    # Check if data directories exist
    data_dirs = ["data/test_cases", "data/jira_tickets"]
    # Iterate through directories to check
    for dir_path in data_dirs:
        # Check if directory exists
        if not Path(dir_path).exists():
            # Log warning if directory doesn't exist
            logger.warning(f"Directory not found: {dir_path}")
    
    # Return success
    return True


# Function to orchestrate all training/ingestion pipelines
def train_model():
    """Run all training/ingestion pipelines."""
    # Print header for training pipeline
    print("\n" + "="*70)
    print(" QE AI SYSTEM - TRAINING PIPELINE")
    print("="*70 + "\n")
    
    # Check prerequisites before starting
    if not check_prerequisites():
        # Print failure message if prerequisites not met
        print("\n❌ Prerequisites check failed. Please fix issues and try again.\n")
        # Return failure
        return False
    
    # Initialize results dictionary to store outcomes
    results = {
        "test_cases": None,
        "jira_tickets": None,
        "screenshots": None
    }
    
    # STEP 1: Ingest test cases
    print("\n📋 Step 1/3: Ingesting Test Cases...")
    print("-" * 70)
    # Try to ingest test cases
    try:
        # Call test case ingestion function
        results["test_cases"] = ingest_test_cases()
        # Check if ingestion was successful
        if results["test_cases"]["success"]:
            # Print success message with count
            print(f"✓ Successfully ingested {results['test_cases']['count']} test cases")
        else:
            # Print warning if there were issues
            print("⚠ Test case ingestion had issues")
    # Handle errors during ingestion
    except Exception as e:
        # Log error
        logger.error(f"Error ingesting test cases: {e}")
        # Print error message
        print(f"❌ Error: {e}")
    
    # STEP 2: Ingest Jira tickets
    print("\n🐛 Step 2/3: Ingesting Jira Tickets...")
    print("-" * 70)
    # Try to ingest Jira tickets
    try:
        # Call Jira ticket ingestion function
        results["jira_tickets"] = ingest_jira_tickets()
        # Check if ingestion was successful
        if results["jira_tickets"]["success"]:
            # Print success message with count
            print(f"✓ Successfully ingested {results['jira_tickets']['count']} Jira tickets")
        else:
            # Print warning if there were issues
            print("⚠ Jira ticket ingestion had issues")
    # Handle errors during ingestion
    except Exception as e:
        # Log error
        logger.error(f"Error ingesting Jira tickets: {e}")
        # Print error message
        print(f"❌ Error: {e}")
    
    # STEP 3: Ingest screenshots (if available)
    print("\n📸 Step 3/3: Ingesting Screenshots...")
    print("-" * 70)
    # Try to ingest screenshots
    try:
        # Create Path object for screenshots directory
        screenshots_dir = Path("data/screenshots")
        # Check if directory exists and has PNG files
        if screenshots_dir.exists() and list(screenshots_dir.glob("*.png")):
            # Call screenshot ingestion function
            results["screenshots"] = ingest_screenshots()
            # Check if ingestion was successful
            if results["screenshots"]["success"]:
                # Print success message with count
                print(f"✓ Successfully ingested {results['screenshots']['count']} screenshots")
            else:
                # Print warning if there were issues
                print("⚠ Screenshot ingestion had issues")
        else:
            # Print message if no screenshots available
            print("⚠ No screenshots found. You can add screenshots later and run screenshot ingestion separately.")
            # Set default result
            results["screenshots"] = {"success": True, "count": 0, "message": "No screenshots to process"}
    # Handle errors during ingestion
    except Exception as e:
        # Log error
        logger.error(f"Error ingesting screenshots: {e}")
        # Print error message
        print(f"❌ Error: {e}")
    
    # Print final summary
    print("\n" + "="*70)
    print(" TRAINING COMPLETE")
    print("="*70)
    # Print count of ingested test cases
    print(f"Test Cases: {results['test_cases']['count'] if results['test_cases'] else 0}")
    # Print count of ingested Jira tickets
    print(f"Jira Tickets: {results['jira_tickets']['count'] if results['jira_tickets'] else 0}")
    # Print count of ingested screenshots
    print(f"Screenshots: {results['screenshots']['count'] if results['screenshots'] else 0}")
    print("="*70 + "\n")
    
    # Log completion
    logger.info("Training pipeline completed")
    
    # Return success
    return True


# Check if script is run directly
if __name__ == "__main__":
    # Call train_model function
    success = train_model()
    # Exit with appropriate code (0 for success, 1 for failure)
    sys.exit(0 if success else 1)
