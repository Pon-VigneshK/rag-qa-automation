"""Prompt templates for test case generation.

Each template is a format string filled in by services/test_case_generator.py. The
placeholders in braces are the only inputs the model sees, so whatever the service
passes there is the entire grounding for the generated tests - an empty {context}
means the model is working from general knowledge, not from your project.
"""

# System prompt shared by every test case request. Sets the persona once so
# the individual templates only have to describe the task.
TEST_CASE_SYSTEM_PROMPT = """You are an expert QA engineer specializing in comprehensive test case creation. 
Your test cases are thorough, cover edge cases, and follow industry best practices.
You create test cases in a clear, structured format that any tester can follow."""


# Happy-path scenarios: the feature working as intended.
# Placeholders: {feature_description}, {context} (screenshot analysis + RAG hits).
POSITIVE_TEST_CASE_PROMPT = """Generate positive test cases for the following feature/functionality.

Feature Description:
{feature_description}

{context}

Create comprehensive positive test cases that verify the feature works correctly under normal conditions.

For each test case, include:
1. Test Case ID (e.g., TC_001)
2. Test Case Title
3. Priority (High/Medium/Low)
4. Preconditions
5. Test Steps (numbered, clear actions)
6. Expected Results
7. Test Data (if applicable)

Generate at least 5-8 positive test cases covering different aspects of the functionality."""


# Failure scenarios: invalid input, missing permissions, broken preconditions.
# Placeholders: {feature_description}, {context}.
NEGATIVE_TEST_CASE_PROMPT = """Generate negative test cases for the following feature/functionality.

Feature Description:
{feature_description}

{context}

Create comprehensive negative test cases that verify error handling, validation, and boundary conditions.

Focus on:
- Invalid inputs
- Boundary values
- Missing required fields
- Unauthorized access
- Data format errors
- System constraints violations

For each test case, include:
1. Test Case ID (e.g., TC_NEG_001)
2. Test Case Title
3. Priority (High/Medium/Low)
4. Preconditions
5. Test Steps
6. Expected Results (error messages, validation failures)
7. Test Data

Generate at least 5-7 negative test cases."""


# Boundary scenarios: limits, empty and maximum values, concurrency, timing.
# Placeholders: {feature_description}, {context}.
EDGE_CASE_PROMPT = """Generate edge case test cases for the following feature/functionality.

Feature Description:
{feature_description}

{context}

Create test cases for edge cases and boundary conditions:
- Minimum/maximum values
- Empty/null inputs
- Special characters
- Extremely large datasets
- Concurrent operations
- Network failures
- Timeout scenarios

For each test case, include complete details as per standard test case format.

Generate at least 3-5 edge case test cases."""


# Used when the feature is described by an image rather than by text - the
# vision model's analysis is passed in as {screenshot_analysis}.
# Placeholders: {screenshot_analysis}, {page_name}.
SCREENSHOT_BASED_TEST_CASE_PROMPT = """Based on the following screenshot analysis, generate comprehensive test cases.

Screenshot Analysis:
{screenshot_analysis}

Feature/Page: {page_name}

{context}

Create test cases that cover:
1. All visible UI elements (buttons, forms, links)
2. Form validations
3. Navigation flows
4. Data entry scenarios
5. Error conditions

Generate both positive and negative test cases (at least 10 total)."""


# A worked example appended to a prompt when the output format matters more
# than the content. Showing one filled-in case is more reliable than
# describing the format in prose.
TEST_CASE_FORMAT_EXAMPLE = """
Example Test Case Format:

**Test Case ID:** TC_001
**Title:** Verify user can successfully register with valid credentials
**Priority:** High
**Preconditions:** 
- User is on the registration page
- Database is accessible

**Test Steps:**
1. Enter valid first name in 'First Name' field
2. Enter valid last name in 'Last Name' field  
3. Enter valid email in 'Email' field
4. Enter strong password in 'Password' field
5. Re-enter same password in 'Confirm Password' field
6. Click 'Register' button

**Expected Results:**
- User account is created successfully
- Confirmation message "Registration successful" is displayed
- User is redirected to dashboard page
- Welcome email is sent to provided email address

**Test Data:**
- First Name: John
- Last Name: Doe
- Email: john.doe@example.com
- Password: Test@1234

---

Follow this format for all generated test cases.
"""
