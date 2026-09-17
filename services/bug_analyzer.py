"""Bug analysis and defect detection service.

Four separate capabilities, deliberately kept as separate model calls:

    analyze_screenshot_for_bugs   what is visibly wrong on this screen
    analyze_bug_pattern           has this failed before, and why
    assess_severity               how bad is it
    recommend_regression_tests    what else should be re-run after the fix

Splitting them matters. A model asked for "analysis" of a defect produces a paragraph
that touches everything and commits to nothing; asked for severity alone it weighs
severity against stated criteria. Each call is also grounded in the Jira history, so
a recurring defect is recognised as recurring rather than analysed from scratch.
"""
from typing import Dict, Any, Optional
from core.bedrock_client import bedrock_client
from core.rag_pipeline import rag_pipeline
from services.screenshot_analyzer import screenshot_analyzer
from prompts.bug_prompts import *
from utils.logger import get_logger

logger = get_logger(__name__)


class BugAnalyzer:
    """Analyze bugs and detect defects."""
    
    def __init__(self):
        """Initialize bug analyzer."""
        # Bedrock performs the reasoning
        self.llm = bedrock_client
        # RAG supplies the defect history this bug is compared against
        self.rag = rag_pipeline
        # The vision service finds what is visibly wrong on a screen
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
        
        # Two passes over the same image, because they find different things. The
        # comprehensive pass describes what the screen IS - every element and action.
        screenshot_analysis = self.screenshot_analyzer.analyze_screenshot(
            screenshot_path,
            analysis_type="comprehensive"
        )
        
        # The bug pass asks specifically what is WRONG. Asked only to "analyze", a
        # vision model describes a broken layout without calling it broken.
        bug_detection = self.screenshot_analyzer.detect_visual_bugs(screenshot_path)
        
        # Pull past defects for this page so known-recurring issues are recognised
        # rather than reported as novel findings
        context = self.rag.retrieve_context(
            query=f"UI bugs visual defects {page_name}",
            collections=["jira"]
        )
        
        prompt = SCREENSHOT_BUG_DETECTION_PROMPT.format(
            screenshot_analysis=screenshot_analysis["analysis"],
            page_name=page_name
        )
        
        # Only append the history when there is some - an empty "Historical bugs:"
        # heading invites the model to invent entries to put under it
        if context.get("context_text"):
            prompt += f"\n\nHistorical similar bugs:\n{context['context_text']}"
        
        detailed_analysis = self.llm.generate_text(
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
        
        # Search both the defect history and the test cases: an existing test that
        # should have caught this is as useful a finding as a similar past defect
        context = self.rag.retrieve_context(
            query=bug_description,
            collections=["jira", "test_cases"]
        )
        
        # When nothing matched, say so explicitly in the prompt. The model then
        # reports "no similar bugs" instead of manufacturing a resemblance.
        prompt = BUG_PATTERN_ANALYSIS_PROMPT.format(
            bug_description=bug_description,
            context=context.get("context_text", "No similar bugs found in knowledge base.")
        )
        
        pattern_analysis = self.llm.generate_text(
            prompt=prompt,
            system_prompt=BUG_ANALYSIS_SYSTEM_PROMPT,
            max_tokens=2500
        )
        
        # Return the matched documents alongside the analysis so a human can check
        # what the conclusion was actually based on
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
        
        # Root cause is a second, separate call. Folded into the pattern prompt it
        # gets a sentence; asked on its own it gets reasoned through.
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
        
        # Severity is domain-dependent: a truncated label is cosmetic in most apps and
        # a patient-safety issue in an EHR. Default the domain rather than leave it blank.
        prompt = BUG_SEVERITY_ASSESSMENT_PROMPT.format(
            bug_description=bug_description,
            app_context=app_context if app_context else "Healthcare EHR system"
        )
        
        assessment = self.llm.generate_text(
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
        
        # Search the existing test cases so recommendations name real tests to re-run,
        # rather than describing tests that would have to be written first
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
        
        recommendations = self.llm.generate_text(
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
        """Reason from the symptom to the underlying cause.

        Given the historical context as well as the bug, so a cause that has already
        been diagnosed once is recognised instead of re-derived.
        """
        prompt = BUG_ROOT_CAUSE_PROMPT.format(
            bug_details=bug_details,
            historical_context=historical_context
        )
        
        return self.llm.generate_text(
            prompt=prompt,
            system_prompt=BUG_ANALYSIS_SYSTEM_PROMPT,
            max_tokens=2000
        )


# A single shared instance - the analyzer holds no per-request state
bug_analyzer = BugAnalyzer()
