"""Prompt templates for workflow extraction.

Filled in by services/workflow_extractor.py. A workflow is what a user actually does
end to end, which is rarely written down anywhere - these templates reconstruct it
from screenshots or from whatever the knowledge base holds.
"""

# System prompt shared by every workflow request. The business-analyst persona
# keeps the output at the level of user intent rather than UI mechanics.
WORKFLOW_SYSTEM_PROMPT = """You are an expert business analyst specializing in mapping user workflows and journeys.
You can analyze UI screenshots and documentation to identify complete end-to-end workflows."""


# Workflows reachable from one screen. Asks for decision points explicitly,
# because branches are where untested paths hide.
# Placeholders: {screenshot_analysis}, {page_name}.
SINGLE_SCREENSHOT_WORKFLOW_PROMPT = """Analyze this screenshot and identify all possible workflows/user journeys that can be performed from this page.

Screenshot Analysis:
{screenshot_analysis}

Page: {page_name}

For each workflow, provide:
1. Workflow Name
2. Workflow Description
3. Steps involved
4. Decision points (if any)
5. Prerequisites
6. Expected outcomes
7. Pages/screens involved

Identify at least 3-5 workflows."""


# Stitches a sequence of screens into one end-to-end journey.
# Placeholders: {screenshots_analysis} (the ordered per-screen analyses).
MULTI_SCREENSHOT_WORKFLOW_PROMPT = """Based on the following sequence of screenshots, map the complete end-to-end workflow.

Screenshots Analysis:
{screenshots_analysis}

Create a comprehensive workflow document that includes:
1. Workflow Name
2. Workflow Description
3. Step-by-step user journey
4. Decision points and alternative paths
5. Integration points
6. Error scenarios
7. Workflow diagram (text-based)

Provide detailed workflow mapping."""


# Builds workflows from retrieved documents instead of images - used when there
# are no screenshots but the knowledge base has requirements or test cases.
# Placeholders: {query}, {context}.
WORKFLOW_EXTRACTION_FROM_CONTEXT = """Based on the retrieved context about the application, identify and document the main workflows.

Context:
{context}

Query: {query}

Document the workflows including:
- Primary workflows (main user journeys)
- Secondary workflows (auxiliary features)
- Admin workflows
- Error handling workflows

For each workflow:
1. Name
2. Description
3. User roles involved
4. Detailed steps
5. Prerequisites
6. Success criteria"""


# Renders an already-described workflow as a text diagram, so it can be pasted
# into a ticket or a document.
# Placeholders: {workflow_description}.
WORKFLOW_DIAGRAM_PROMPT = """Create a text-based workflow diagram for the following user journey.

Workflow Description:
{workflow_description}

Create a clear, text-based diagram using:
- [Start] for beginning
- [Action] for user actions
- [Decision?] for decision points
- [System] for system actions
- [End] for completion
- --> for flow direction

Example format:
[Start] --> [User enters credentials] --> [Decision: Valid?] 
  Yes --> [System: Load dashboard] --> [End]
  No --> [System: Show error] --> [User enters credentials]
"""
