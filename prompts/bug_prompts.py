"""Prompt templates for bug analysis and defect detection.

Filled in by services/bug_analyzer.py. The analysis templates are deliberately
structured into named categories: a model asked for "any bugs" returns whatever it
notices first, while a model asked for each category in turn covers the ground
systematically.
"""

# System prompt shared by every bug request. The 'thinks like a manual tester'
# framing is what pushes the model past the obvious functional defects.
BUG_ANALYSIS_SYSTEM_PROMPT = """You are an expert QA engineer with deep expertise in identifying software defects, 
analyzing bug patterns, and providing actionable insights for bug fixes.
You think like a manual tester, identifying issues that might be missed by automation."""


# Visual defect detection from a screenshot analysis. The four named categories
# (UI, functional, usability, data) make the sweep systematic rather than ad hoc.
# Placeholders: {screenshot_analysis}, {page_name}.
SCREENSHOT_BUG_DETECTION_PROMPT = """Analyze this screenshot for potential bugs and defects.

Screenshot Analysis:
{screenshot_analysis}

Page: {page_name}

Identify potential issues in these categories:

1. **UI/Visual Bugs:**
   - Misalignment
   - Inconsistent spacing
   - Font inconsistencies
   - Color issues
   - Broken layouts

2. **Functional Issues:**
   - Missing elements
   - Broken links/buttons
   - Form validation issues
   - Error message problems

3. **Usability Issues:**
   - Poor user experience
   - Confusing navigation
   - Accessibility problems
   - Mobile responsiveness

4. **Data Issues:**
   - Incorrect data display
   - Missing data
   - Data formatting problems

For each identified issue, provide:
- Bug ID (e.g., BUG_001)
- Bug Title
- Bug Description
- Severity (Critical/High/Medium/Low)
- Priority (P1/P2/P3/P4)
- Steps to Reproduce
- Expected vs Actual Result
- Suggested Fix"""


# Matches a new defect against the historical ones retrieved from the knowledge
# base, so recurring failures are recognised as recurring.
# Placeholders: {bug_description}, {similar_bugs}.
BUG_PATTERN_ANALYSIS_PROMPT = """Analyze the following bug description and find similar historical bugs.

Bug Description:
{bug_description}

Historical Bugs Context:
{context}

Provide:
1. Similar historical bugs (if any)
2. Root cause hypothesis based on patterns
3. Recommended severity and priority
4. Detailed reproduction steps
5. Potential areas affected
6. Regression test recommendations
7. Prevention strategies

Think like an experienced tester who has seen similar issues before."""


# Reasons from symptom to cause. Asked separately from pattern matching because
# a model that has already found a similar bug tends to stop looking.
# Placeholders: {bug_description}, {context}.
BUG_ROOT_CAUSE_PROMPT = """Analyze this bug and provide root cause analysis.

Bug Details:
{bug_details}

Similar Historical Issues:
{historical_context}

Provide comprehensive root cause analysis:

1. **Symptoms:** What is observed
2. **Immediate Cause:** What directly caused the bug
3. **Root Cause:** Underlying issue
4. **Contributing Factors:** Other factors involved
5. **Impact Analysis:** 
   - Affected features
   - Affected users
   - Business impact
6. **Recommended Fix:** Detailed solution
7. **Prevention:** How to avoid similar issues
8. **Related Test Cases:** Tests that should have caught this"""


# Turns a fix into a list of tests to re-run - the coverage question that
# usually gets skipped once a defect is understood.
# Placeholders: {bug_description}, {fix_description}, {context}.
REGRESSION_TEST_RECOMMENDATION_PROMPT = """Based on this bug fix, recommend regression tests.

Bug Fixed:
{bug_description}

Fix Description:
{fix_description}

Recommend comprehensive regression tests:

1. **Direct Impact Tests:** Test the fixed functionality
2. **Related Feature Tests:** Test connected features
3. **Integration Tests:** Test integrated components
4. **Performance Tests:** Verify performance impact
5. **Backward Compatibility:** Ensure no breaking changes

For each test area, provide:
- Test scenarios
- Priority
- Test data requirements
- Expected results"""


# Severity and priority as a separate call, so the judgement is made against
# stated criteria rather than absorbed into a longer answer.
# Placeholders: {bug_description}, {context}.
BUG_SEVERITY_ASSESSMENT_PROMPT = """Assess the severity and priority of this bug.

Bug Description:
{bug_description}

Application Context:
{app_context}

Provide assessment:

**Severity:** (Critical/High/Medium/Low)
- Critical: System crash, data loss, security breach
- High: Major functionality broken, no workaround
- Medium: Functionality broken, workaround available
- Low: Minor issue, cosmetic

**Priority:** (P1/P2/P3/P4)
- P1: Fix immediately, blocks release
- P2: Fix before release
- P3: Fix in next sprint
- P4: Fix when time permits

**Justification:** Explain the assessment

**Business Impact:** 
- User impact
- Revenue impact  
- Reputation impact

**Recommended Action:** What should be done immediately"""
