"""Workflow extraction service.

A workflow is what a user actually does from start to finish - register a patient,
order a lab test, discharge someone. It is rarely written down anywhere: the UI shows
individual screens, the requirements describe individual features, and the journey
between them lives in people's heads.

This service reconstructs it from whichever evidence exists - a single screen, an
ordered sequence of screens, or the knowledge base - and can render the result as a
text diagram for a ticket.
"""
from typing import Dict, Any, List, Optional
from core.bedrock_client import bedrock_client
from core.rag_pipeline import rag_pipeline
from services.screenshot_analyzer import screenshot_analyzer
from prompts.workflow_prompts import *
from utils.logger import get_logger

logger = get_logger(__name__)


class WorkflowExtractor:
    """Extract and map user workflows."""
    
    def __init__(self):
        """Initialize workflow extractor."""
        # Bedrock reconstructs the journey from the evidence
        self.llm = bedrock_client
        # RAG supplies documentation when there are no screenshots to work from
        self.rag = rag_pipeline
        # The vision service turns each screen into a description
        self.screenshot_analyzer = screenshot_analyzer
        logger.info("Initialized WorkflowExtractor")
    
    def extract_from_screenshot(self, screenshot_path: str, page_name: str = "Unknown") -> Dict[str, Any]:
        """
        Extract workflows from a single screenshot.
        
        Args:
            screenshot_path: Path to screenshot
            page_name: Name of the page
            
        Returns:
            Extracted workflows
        """
        logger.info(f"Extracting workflows from screenshot: {page_name}")
        
        # Analyze screenshot
        screenshot_analysis = self.screenshot_analyzer.analyze_screenshot(
            screenshot_path,
            analysis_type="workflow"
        )
        
        # Generate workflow extraction prompt
        prompt = SINGLE_SCREENSHOT_WORKFLOW_PROMPT.format(
            screenshot_analysis=screenshot_analysis["analysis"],
            page_name=page_name
        )
        
        # Extract workflows
        workflows = self.llm.generate_text(
            prompt=prompt,
            system_prompt=WORKFLOW_SYSTEM_PROMPT,
            max_tokens=2500
        )
        
        return {
            "page_name": page_name,
            "screenshot_path": screenshot_path,
            "workflows": workflows,
            "screenshot_analysis": screenshot_analysis["analysis"]
        }
    
    # Several screens in order carry information a single screen cannot: the
    # transitions between them, which is where most workflow defects live.
    def extract_from_multiple_screenshots(
        self,
        screenshots: List[Dict[str, str]],
        workflow_name: str = "User Journey"
    ) -> Dict[str, Any]:
        """
        Extract end-to-end workflow from multiple screenshots.
        
        Args:
            screenshots: List of {"path": str, "page_name": str, "order": int}
            workflow_name: Name of the workflow
            
        Returns:
            Complete workflow mapping
        """
        logger.info(f"Extracting workflow from {len(screenshots)} screenshots")
        
        # Analyze all screenshots
        analyses = []
        for screenshot in sorted(screenshots, key=lambda x: x.get("order", 0)):
            analysis = self.screenshot_analyzer.analyze_screenshot(
                screenshot["path"],
                analysis_type="workflow"
            )
            analyses.append({
                "page_name": screenshot.get("page_name", "Unknown"),
                "order": screenshot.get("order", 0),
                "analysis": analysis["analysis"]
            })
        
        # Combine analyses
        combined_analysis = "\n\n".join([
            f"Step {a['order']}: {a['page_name']}\n{a['analysis']}"
            for a in analyses
        ])
        
        # Generate workflow mapping
        prompt = MULTI_SCREENSHOT_WORKFLOW_PROMPT.format(
            screenshots_analysis=combined_analysis
        )
        
        workflow = self.llm.generate_text(
            prompt=prompt,
            system_prompt=WORKFLOW_SYSTEM_PROMPT,
            max_tokens=3000
        )
        
        return {
            "workflow_name": workflow_name,
            "screenshots_count": len(screenshots),
            "workflow_mapping": workflow,
            "screenshots_analyses": analyses
        }
    
    # The fallback path when no screenshots exist - reconstruct the journey from
    # whatever requirements, test cases and tickets the knowledge base holds.
    def extract_from_context(self, query: str) -> Dict[str, Any]:
        """
        Extract workflows based on RAG context.
        
        Args:
            query: Query about workflows (e.g., "patient registration workflow")
            
        Returns:
            Workflow information from knowledge base
        """
        logger.info(f"Extracting workflow from context: {query}")
        
        # Retrieve context
        context = self.rag.retrieve_context(
            query=query,
            collections=["screenshots", "requirements", "test_cases"]
        )
        
        # Generate workflow documentation
        prompt = WORKFLOW_EXTRACTION_FROM_CONTEXT.format(
            context=context.get("context_text", ""),
            query=query
        )
        
        workflows = self.llm.generate_text(
            prompt=prompt,
            system_prompt=WORKFLOW_SYSTEM_PROMPT,
            max_tokens=2500
        )
        
        return {
            "query": query,
            "workflows": workflows,
            "sources": context.get("sources", [])
        }
    
    # Rendering only - takes a workflow that has already been described and formats
    # it as a diagram, so no retrieval or vision work is needed here.
    def generate_workflow_diagram(self, workflow_description: str) -> str:
        """
        Generate text-based workflow diagram.
        
        Args:
            workflow_description: Description of the workflow
            
        Returns:
            Text-based diagram
        """
        logger.info("Generating workflow diagram")
        
        prompt = WORKFLOW_DIAGRAM_PROMPT.format(
            workflow_description=workflow_description
        )
        
        diagram = self.llm.generate_text(
            prompt=prompt,
            system_prompt=WORKFLOW_SYSTEM_PROMPT,
            max_tokens=1500
        )
        
        return diagram


# A single shared instance - the extractor holds no per-request state
workflow_extractor = WorkflowExtractor()
