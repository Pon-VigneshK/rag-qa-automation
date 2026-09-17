"""Test case generation service.

Generates positive, negative and edge-case scenarios for a feature. Each category is
a separate model call rather than one request for "all the tests": asked for
everything at once a model produces a few of each and stops, while asked for negative
cases specifically it works the failure modes properly.

Generation is grounded two ways - a screenshot (what the feature looks like) and RAG
context (what the team's existing tests look like) - so output matches house style
instead of being generically correct.
"""
from typing import Dict, Any, List, Optional
from core.bedrock_client import bedrock_client
from core.rag_pipeline import rag_pipeline
from services.screenshot_analyzer import screenshot_analyzer
from prompts.test_case_prompts import *
from utils.logger import get_logger

logger = get_logger(__name__)


class TestCaseGenerator:
    """Generate test cases using AI."""
    
    def __init__(self):
        """Initialize test case generator."""
        # Bedrock handles the generation itself
        self.llm = bedrock_client
        # RAG supplies examples of the team's existing test cases
        self.rag = rag_pipeline
        # The vision service turns a screenshot into text the text model can use
        self.screenshot_analyzer = screenshot_analyzer
        logger.info("Initialized TestCaseGenerator")
    
    def generate_test_cases(
        self,
        feature_description: str,
        test_types: List[str] = None,
        screenshot_path: Optional[str] = None,
        use_rag: bool = True
    ) -> Dict[str, Any]:
        """
        Generate comprehensive test cases for a feature.
        
        Args:
            feature_description: Description of the feature to test
            test_types: Types of tests to generate (positive, negative, edge)
            screenshot_path: Optional screenshot for context
            use_rag: Whether to use RAG for retrieving similar test cases
            
        Returns:
            Generated test cases
        """
        logger.info(f"Generating test cases for: {feature_description[:100]}...")
        
        # Cover all three categories unless the caller asked for a subset
        if test_types is None:
            test_types = ["positive", "negative", "edge"]
        
        # The result keeps the categories separate so the UI can show them as tabs
        results = {
            "feature": feature_description,
            "test_cases": {},
            "screenshot_analysis": None
        }
        
        # Grounding 1: the screenshot, described by the vision model. This is what
        # turns "test the search form" into tests that name the actual fields.
        screenshot_context = ""
        if screenshot_path:
            logger.debug("Analyzing screenshot for context")
            screenshot_analysis = self.screenshot_analyzer.analyze_screenshot(screenshot_path)
            results["screenshot_analysis"] = screenshot_analysis["analysis"]
            screenshot_context = f"\n\nScreenshot Analysis:\n{screenshot_analysis['analysis']}"
        
        # Grounding 2: the team's own test cases and requirements. Restricted to those
        # two collections - Jira tickets and screenshots would just add noise here.
        rag_context = ""
        if use_rag:
            logger.debug("Retrieving context from RAG")
            context = self.rag.retrieve_context(
                query=feature_description,
                collections=["test_cases", "requirements"]
            )
            if context["context_text"]:
                rag_context = f"\n\nRelevant Context from Knowledge Base:\n{context['context_text']}"
        
        # One call per category, each with its own prompt and the same grounding
        for test_type in test_types:
            logger.debug(f"Generating {test_type} test cases")
            
            if test_type == "positive":
                test_cases = self._generate_positive_tests(
                    feature_description, 
                    screenshot_context + rag_context
                )
            elif test_type == "negative":
                test_cases = self._generate_negative_tests(
                    feature_description,
                    screenshot_context + rag_context
                )
            elif test_type == "edge":
                test_cases = self._generate_edge_cases(
                    feature_description,
                    screenshot_context + rag_context
                )
            else:
                # An unrecognised category is skipped rather than failing the whole
                # request - the other categories are still worth returning
                logger.warning(f"Unknown test type: {test_type}")
                continue
            
            results["test_cases"][test_type] = test_cases
        
        return results
    
    def generate_from_screenshot(self, screenshot_path: str, page_name: str = "Unknown") -> Dict[str, Any]:
        """
        Generate test cases based solely on screenshot analysis.
        
        Args:
            screenshot_path: Path to screenshot
            page_name: Name of the page
            
        Returns:
            Generated test cases
        """
        logger.info(f"Generating test cases from screenshot: {page_name}")
        
        # The comprehensive analysis is the richest description available - it names
        # elements, actions and workflows, all of which become test material
        screenshot_analysis = self.screenshot_analyzer.analyze_screenshot(
            screenshot_path,
            analysis_type="comprehensive"
        )
        
        # Pull existing tests for this page so the new ones follow the same shape
        context = self.rag.retrieve_context(
            query=f"Test cases for {page_name}",
            collections=["test_cases"]
        )
        
        rag_context = context.get("context_text", "")
        
        # Build the prompt from the analysis rather than from the image: the text
        # model never sees the screenshot, only the vision model's description of it
        prompt = SCREENSHOT_BASED_TEST_CASE_PROMPT.format(
            screenshot_analysis=screenshot_analysis["analysis"],
            page_name=page_name,
            context=f"Similar test cases:\n{rag_context}" if rag_context else ""
        )
        
        # Append a worked example - showing the format is more reliable than
        # describing it, and keeps output parseable downstream
        prompt += "\n\n" + TEST_CASE_FORMAT_EXAMPLE
        
        test_cases = self.llm.generate_text(
            prompt=prompt,
            system_prompt=TEST_CASE_SYSTEM_PROMPT,
            max_tokens=3000
        )
        
        return {
            "page_name": page_name,
            "screenshot_path": screenshot_path,
            "screenshot_analysis": screenshot_analysis["analysis"],
            "test_cases": test_cases
        }
    
    def _generate_positive_tests(self, feature_description: str, context: str) -> str:
        """Generate positive test cases - the feature working as intended."""
        # Each private generator is the same shape: pick the category's prompt, fill
        # in the feature and its grounding, append the format example, and generate
        prompt = POSITIVE_TEST_CASE_PROMPT.format(
            feature_description=feature_description,
            context=context
        )
        prompt += "\n\n" + TEST_CASE_FORMAT_EXAMPLE
        
        return self.llm.generate_text(
            prompt=prompt,
            system_prompt=TEST_CASE_SYSTEM_PROMPT,
            max_tokens=3000
        )
    
    def _generate_negative_tests(self, feature_description: str, context: str) -> str:
        """Generate negative test cases - invalid input, bad state, missing rights."""
        prompt = NEGATIVE_TEST_CASE_PROMPT.format(
            feature_description=feature_description,
            context=context
        )
        prompt += "\n\n" + TEST_CASE_FORMAT_EXAMPLE
        
        return self.llm.generate_text(
            prompt=prompt,
            system_prompt=TEST_CASE_SYSTEM_PROMPT,
            max_tokens=3000
        )
    
    def _generate_edge_cases(self, feature_description: str, context: str) -> str:
        """Generate edge cases - boundaries, empty and maximum values, timing."""
        prompt = EDGE_CASE_PROMPT.format(
            feature_description=feature_description,
            context=context
        )
        prompt += "\n\n" + TEST_CASE_FORMAT_EXAMPLE
        
        return self.llm.generate_text(
            prompt=prompt,
            system_prompt=TEST_CASE_SYSTEM_PROMPT,
            max_tokens=3000
        )


# A single shared instance: the service holds no per-request state, so one instance
# serves the whole application
test_case_generator = TestCaseGenerator()
