"""Test case generation service."""
from typing import Dict, Any, List, Optional
from core.ollama_client import ollama_client
from core.rag_pipeline import rag_pipeline
from services.screenshot_analyzer import screenshot_analyzer
from prompts.test_case_prompts import *
from utils.logger import get_logger

logger = get_logger(__name__)


class TestCaseGenerator:
    """Generate test cases using AI."""
    
    def __init__(self):
        """Initialize test case generator."""
        self.ollama = ollama_client
        self.rag = rag_pipeline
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
        
        if test_types is None:
            test_types = ["positive", "negative", "edge"]
        
        results = {
            "feature": feature_description,
            "test_cases": {},
            "screenshot_analysis": None
        }
        
        # Analyze screenshot if provided
        screenshot_context = ""
        if screenshot_path:
            logger.debug("Analyzing screenshot for context")
            screenshot_analysis = self.screenshot_analyzer.analyze_screenshot(screenshot_path)
            results["screenshot_analysis"] = screenshot_analysis["analysis"]
            screenshot_context = f"\n\nScreenshot Analysis:\n{screenshot_analysis['analysis']}"
        
        # Get context from RAG
        rag_context = ""
        if use_rag:
            logger.debug("Retrieving context from RAG")
            context = self.rag.retrieve_context(
                query=feature_description,
                collections=["test_cases", "requirements"]
            )
            if context["context_text"]:
                rag_context = f"\n\nRelevant Context from Knowledge Base:\n{context['context_text']}"
        
        # Generate different types of test cases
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
        
        # Analyze screenshot comprehensively
        screenshot_analysis = self.screenshot_analyzer.analyze_screenshot(
            screenshot_path,
            analysis_type="comprehensive"
        )
        
        # Get context from RAG
        context = self.rag.retrieve_context(
            query=f"Test cases for {page_name}",
            collections=["test_cases"]
        )
        
        rag_context = context.get("context_text", "")
        
        # Generate test cases using screenshot
        prompt = SCREENSHOT_BASED_TEST_CASE_PROMPT.format(
            screenshot_analysis=screenshot_analysis["analysis"],
            page_name=page_name,
            context=f"Similar test cases:\n{rag_context}" if rag_context else ""
        )
        
        prompt += "\n\n" + TEST_CASE_FORMAT_EXAMPLE
        
        test_cases = self.ollama.generate_text(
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
        """Generate positive test cases."""
        prompt = POSITIVE_TEST_CASE_PROMPT.format(
            feature_description=feature_description,
            context=context
        )
        prompt += "\n\n" + TEST_CASE_FORMAT_EXAMPLE
        
        return self.ollama.generate_text(
            prompt=prompt,
            system_prompt=TEST_CASE_SYSTEM_PROMPT,
            max_tokens=3000
        )
    
    def _generate_negative_tests(self, feature_description: str, context: str) -> str:
        """Generate negative test cases."""
        prompt = NEGATIVE_TEST_CASE_PROMPT.format(
            feature_description=feature_description,
            context=context
        )
        prompt += "\n\n" + TEST_CASE_FORMAT_EXAMPLE
        
        return self.ollama.generate_text(
            prompt=prompt,
            system_prompt=TEST_CASE_SYSTEM_PROMPT,
            max_tokens=3000
        )
    
    def _generate_edge_cases(self, feature_description: str, context: str) -> str:
        """Generate edge case test cases."""
        prompt = EDGE_CASE_PROMPT.format(
            feature_description=feature_description,
            context=context
        )
        prompt += "\n\n" + TEST_CASE_FORMAT_EXAMPLE
        
        return self.ollama.generate_text(
            prompt=prompt,
            system_prompt=TEST_CASE_SYSTEM_PROMPT,
            max_tokens=3000
        )


# Global generator instance
test_case_generator = TestCaseGenerator()
