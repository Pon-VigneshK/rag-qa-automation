"""Bug analysis and defect detection service."""
from typing import Dict, Any, Optional
from core.ollama_client import ollama_client
from core.rag_pipeline import rag_pipeline
from services.screenshot_analyzer import screenshot_analyzer
from prompts.bug_prompts import *
from utils.logger import get_logger

logger = get_logger(__name__)


class BugAnalyzer:
    """Analyze bugs and detect defects."""
    
    def __init__(self):
        """Initialize bug analyzer."""
        self.ollama = ollama_client
        self.rag = rag_pipeline
        self.screenshot_analyzer = screenshot_analyzer
        logger.info("Initialized BugAnalyzer")
    
    def analyze_screenshot_for_bugs(
        self,
        screenshot_path: str,
        page_name: str = "Unknown"
    ) -> Dict[str, Any]:
        """
        Analyze screenshot for potential bugs and defects.
        
        Args:
            screenshot_path: Path to screenshot
            page_name: Name of the page
            
        Returns:
            Detected bugs and issues
        """
        logger.info(f"Analyzing screenshot for bugs: {page_name}")
        
        # First get comprehensive screenshot analysis
        screenshot_analysis = self.screenshot_analyzer.analyze_screenshot(
            screenshot_path,
            analysis_type="comprehensive"
        )
        
        # Then specifically analyze for bugs
        bug_detection = self.screenshot_analyzer.detect_visual_bugs(screenshot_path)
        
        # Generate detailed bug analysis with context from historical bugs
        context = self.rag.retrieve_context(
            query=f"UI bugs visual defects {page_name}",
            collections=["jira"]
        )
        
        prompt = SCREENSHOT_BUG_DETECTION_PROMPT.format(
            screenshot_analysis=screenshot_analysis["analysis"],
            page_name=page_name
        )
        
        if context.get("context_text"):
            prompt += f"\n\nHistorical similar bugs:\n{context['context_text']}"
        
        detailed_analysis = self.ollama.generate_text(
            prompt=prompt,
            system_prompt=BUG_ANALYSIS_SYSTEM_PROMPT,
            max_tokens=2500
        )
        
        return {
            "page_name": page_name,
            "screenshot_path": screenshot_path,
            "visual_bugs": bug_detection["bugs_detected"],
            "detailed_analysis": detailed_analysis,
            "similar_historical_bugs": context.get("sources", [])[:3]
        }
    
    def analyze_bug_pattern(
        self,
        bug_description: str,
        include_root_cause: bool = True
    ) -> Dict[str, Any]:
        """
        Analyze a bug and find similar historical patterns.
        
        Args:
            bug_description: Description of the bug
            include_root_cause: Whether to perform root cause analysis
            
        Returns:
            Bug pattern analysis
        """
        logger.info("Analyzing bug pattern")
        
        # Retrieve similar bugs from knowledge base
        context = self.rag.retrieve_context(
            query=bug_description,
            collections=["jira", "test_cases"]
        )
        
        # Perform pattern analysis
        prompt = BUG_PATTERN_ANALYSIS_PROMPT.format(
            bug_description=bug_description,
            context=context.get("context_text", "No similar bugs found in knowledge base.")
        )
        
        pattern_analysis = self.ollama.generate_text(
            prompt=prompt,
            system_prompt=BUG_ANALYSIS_SYSTEM_PROMPT,
            max_tokens=2500
        )
        
        result = {
            "bug_description": bug_description,
            "pattern_analysis": pattern_analysis,
            "similar_bugs": [
                {
                    "collection": src["collection"],
                    "content": src["document"][:300],
                    "similarity": src["similarity"]
                }
                for src in context.get("sources", [])[:5]
            ]
        }
        
        # Optionally perform root cause analysis
        if include_root_cause:
            root_cause = self._perform_root_cause_analysis(
                bug_description,
                context.get("context_text", "")
            )
            result["root_cause_analysis"] = root_cause
        
        return result
    
    def assess_severity(
        self,
        bug_description: str,
        app_context: str = ""
    ) -> Dict[str, Any]:
        """
        Assess severity and priority of a bug.
        
        Args:
            bug_description: Bug description
            app_context: Application context
            
        Returns:
            Severity and priority assessment
        """
        logger.info("Assessing bug severity")
        
        prompt = BUG_SEVERITY_ASSESSMENT_PROMPT.format(
            bug_description=bug_description,
            app_context=app_context if app_context else "Healthcare EHR system"
        )
        
        assessment = self.ollama.generate_text(
            prompt=prompt,
            system_prompt=BUG_ANALYSIS_SYSTEM_PROMPT,
            max_tokens=1500
        )
        
        return {
            "bug_description": bug_description,
            "assessment": assessment
        }
    
    def recommend_regression_tests(
        self,
        bug_description: str,
        fix_description: str = ""
    ) -> Dict[str, Any]:
        """
        Recommend regression tests after bug fix.
        
        Args:
            bug_description: Description of the bug
            fix_description: Description of the fix
            
        Returns:
            Regression test recommendations
        """
        logger.info("Recommending regression tests")
        
        # Get context from test cases
        context = self.rag.retrieve_context(
            query=bug_description,
            collections=["test_cases"]
        )
        
        prompt = REGRESSION_TEST_RECOMMENDATION_PROMPT.format(
            bug_description=bug_description,
            fix_description=fix_description if fix_description else "Bug fix applied"
        )
        
        if context.get("context_text"):
            prompt += f"\n\nExisting related test cases:\n{context['context_text']}"
        
        recommendations = self.ollama.generate_text(
            prompt=prompt,
            system_prompt=BUG_ANALYSIS_SYSTEM_PROMPT,
            max_tokens=2500
        )
        
        return {
            "bug_description": bug_description,
            "fix_description": fix_description,
            "regression_tests": recommendations,
            "related_test_cases": context.get("sources", [])[:3]
        }
    
    def _perform_root_cause_analysis(
        self,
        bug_details: str,
        historical_context: str
    ) -> str:
        """Perform root cause analysis."""
        prompt = BUG_ROOT_CAUSE_PROMPT.format(
            bug_details=bug_details,
            historical_context=historical_context
        )
        
        return self.ollama.generate_text(
            prompt=prompt,
            system_prompt=BUG_ANALYSIS_SYSTEM_PROMPT,
            max_tokens=2000
        )


# Global analyzer instance
bug_analyzer = BugAnalyzer()
