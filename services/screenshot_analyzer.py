"""Screenshot analysis service, backed by the Bedrock vision model.

This service is the bridge between pixels and text: everything downstream - test
generation, bug analysis, workflow extraction - works from its output rather than
from the image itself, because only this module sends images to the model.

Each method asks one focused question ("what elements are here", "what is wrong
here") instead of one open-ended one. A vision model asked to "analyse" a screen
produces a description; asked what a user can DO on it, it produces test material.
The prompts live inline here rather than in prompts/ because they are tightly
coupled to the method that issues them.
"""
from pathlib import Path
from typing import Dict, Any, Optional
from core.bedrock_client import bedrock_client
from utils.logger import get_logger
from utils.image_utils import get_image_metadata

logger = get_logger(__name__)


class ScreenshotAnalyzer:
    """Analyze screenshots using vision model."""
    
    def __init__(self):
        """Initialize screenshot analyzer."""
        # The Bedrock client handles the multimodal request; Claude models take the
        # image and the question in one Converse call
        self.llm = bedrock_client
        logger.info("Initialized ScreenshotAnalyzer")
    
    def analyze_screenshot(
        self,
        image_path: str,
        analysis_type: str = "comprehensive"
    ) -> Dict[str, Any]:
        """
        Analyze a screenshot comprehensively.
        
        Args:
            image_path: Path to screenshot
            analysis_type: Type of analysis (comprehensive, ui_elements, workflow, bugs)
            
        Returns:
            Analysis results dictionary
        """
        logger.info(f"Analyzing screenshot: {Path(image_path).name}")
        
        # Dimensions and format travel with the result - useful when a finding turns
        # out to be an artefact of the capture rather than a real defect
        metadata = get_image_metadata(image_path)
        
        # One prompt per analysis type. An unrecognised type falls through to the
        # comprehensive prompt rather than failing, since a broad answer is still useful.
        if analysis_type == "ui_elements":
            prompt = self._get_ui_elements_prompt()
        elif analysis_type == "workflow":
            prompt = self._get_workflow_prompt()
        elif analysis_type == "bugs":
            prompt = self._get_bug_detection_prompt()
        else:  # comprehensive
            prompt = self._get_comprehensive_prompt()
        
        # Analyze with vision model
        # The system prompt frames the model as a QA engineer rather than a generic
        # image describer - the same picture yields very different notes either way
        analysis = self.llm.analyze_image(
            image_path=image_path,
            prompt=prompt,
            system_prompt="You are an expert QA engineer analyzing application screenshots."
        )
        
        return {
            "image_path": image_path,
            "image_metadata": metadata,
            "analysis_type": analysis_type,
            "analysis": analysis,
            "raw_response": analysis
        }
    
    def extract_ui_elements(self, image_path: str) -> Dict[str, Any]:
        """
        Extract UI elements from screenshot.
        
        Args:
            image_path: Path to screenshot
            
        Returns:
            Extracted UI elements
        """
        prompt = """Analyze this screenshot and identify all UI elements.

List the following in detail:

1. **Input Fields:**
   - Field labels
   - Field types (text, number, date, etc.)
   - Required/optional indicators

2. **Buttons:**
   - Button text/labels
   - Button types (primary, secondary, submit, cancel)

3. **Links:**
   - Link text
   - Navigation links

4. **Tables/Lists:**
   - Column headers
   - Data displayed

5. **Navigation:**
   - Menu items
   - Breadcrumbs
   - Tabs

6. **Informational Elements:**
   - Labels
   - Help text
   - Error/success messages

7. **Other UI Components:**
   - Dropdowns
   - Checkboxes
   - Radio buttons
   - Icons

Provide a structured list of all elements identified."""
        
        analysis = self.llm.analyze_image(
            image_path=image_path,
            prompt=prompt
        )
        
        return {
            "image_path": image_path,
            "ui_elements": analysis
        }
    
    def identify_page_actions(self, image_path: str) -> Dict[str, Any]:
        """
        Identify what actions a user can perform on this page.

        Actions, not elements: a button is an element, "submit the registration form"
        is an action, and only the second one can be turned into a test case.
        
        Args:
            image_path: Path to screenshot
            
        Returns:
            Possible user actions
        """
        prompt = """Analyze this screenshot and identify all actions a user can perform.

List:
1. **Primary Actions:** Main tasks user can complete
2. **Secondary Actions:** Supporting actions
3. **Data Entry Actions:** Forms to fill
4. **Navigation Actions:** Where user can navigate
5. **Search/Filter Actions:** Search or filter capabilities
6. **CRUD Operations:** Create, Read, Update, Delete operations possible

For each action, specify:
- Action name
- How to perform it
- Expected outcome

Be thorough and comprehensive."""
        
        analysis = self.llm.analyze_image(
            image_path=image_path,
            prompt=prompt
        )
        
        return {
            "image_path": image_path,
            "actions": analysis
        }
    
    def detect_visual_bugs(self, image_path: str) -> Dict[str, Any]:
        """
        Detect potential visual/UI bugs in screenshot.

        Kept separate from analyze_screenshot because the questions pull in opposite
        directions: describing a screen means reporting what is there, while finding
        defects means judging what is there against what should be.
        
        Args:
            image_path: Path to screenshot
            
        Returns:
            Detected issues
        """
        prompt = """Analyze this screenshot for potential UI/visual bugs and issues.

Check for:

1. **Layout Issues:**
   - Elements overlapping
   - Misalignment
   - Inconsistent spacing
   - Elements cut off

2. **Text Issues:**
   - Text truncation
   - Font inconsistencies
   - Text overflow
   - Spelling errors in visible text

3. **Color/Style Issues:**
   - Color contrast problems
   - Inconsistent styling
   - Poor readability

4. **Functionality Issues:**
   - Missing buttons/elements
   - Disabled elements that should be enabled
   - Broken images/icons

5. **Responsive Issues:**
   - Elements not fitting on screen
   - Poor mobile adaptation (if visible)

6. **Accessibility Issues:**
   - Missing labels
   - Poor contrast for readability
   - Missing alternative text indicators

For each issue found, provide:
- Issue description
- Severity (Critical/High/Medium/Low)
- Location on page
- Suggested fix

If no issues found, state "No visual bugs detected"."""
        
        analysis = self.llm.analyze_image(
            image_path=image_path,
            prompt=prompt
        )
        
        return {
            "image_path": image_path,
            "bugs_detected": analysis
        }
    
    def describe_page(self, image_path: str, page_name: Optional[str] = None) -> str:
        """
        Generate comprehensive description of the page.
        
        Args:
            image_path: Path to screenshot
            page_name: Optional page name for context
            
        Returns:
            Page description
        """
        prompt = f"""Provide a comprehensive description of this {"page: " + page_name if page_name else "page"}.

Include:
1. **Page Purpose:** What is this page for?
2. **Main Content:** What is displayed?
3. **User Actions:** What can users do here?
4. **Page Type:** (e.g., form, dashboard, list, detail page)
5. **Key Features:** Important functionality available
6. **Workflow Context:** Where does this fit in user journey?

Provide a detailed, structured description."""
        
        description = self.llm.analyze_image(
            image_path=image_path,
            prompt=prompt
        )
        
        return description
    
    def _get_comprehensive_prompt(self) -> str:
        """Get comprehensive analysis prompt."""
        return """Analyze this screenshot comprehensively from a QA engineer's perspective.

Provide:

1. **Page Overview:**
   - Page type and purpose
   - Main functionality

2. **UI Elements:** List all visible elements

3. **User Actions:** What can users do here?

4. **Workflows:** What workflows does this page support?

5. **Potential Issues:** Any UI bugs or usability concerns

6. **Test Coverage Recommendations:** What should be tested

Provide detailed analysis in structured format."""
    
    def _get_ui_elements_prompt(self) -> str:
        """Get UI elements extraction prompt."""
        return "Identify and list all UI elements in this screenshot with their properties and labels."
    
    def _get_workflow_prompt(self) -> str:
        """Get workflow identification prompt."""
        return "Identify all possible user workflows that can be performed from this page. List each workflow with steps."
    
    def _get_bug_detection_prompt(self) -> str:
        """Get bug detection prompt."""
        return "Analyze this screenshot for potential UI bugs, visual defects, and usability issues. List each issue with severity."


# A single shared instance - the analyzer holds no per-request state
screenshot_analyzer = ScreenshotAnalyzer()
