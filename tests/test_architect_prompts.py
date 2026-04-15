"""
Golden File Tests for Architect Agent Prompts

Verifies that the Architect agent prompt produces valid SPEC.md files
with all required sections.

Run with: python -m pytest tests/test_architect_prompts.py -v
"""

import os
import re
import sys
from pathlib import Path

import pytest

# Add project root to path
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


# =============================================================================
# Golden SPEC.md Template
# =============================================================================

# This defines the required structure for a valid SPEC.md
SPEC_REQUIRED_SECTIONS = [
    r"^#\s+.+",  # Feature Name (H1)
    r"##\s+Overview",  # Overview section
    r"##\s+Functionality\s+Specification",  # Functionality Specification
    r"###\s+Core\s+Features",  # Core Features subsection
    r"###\s+User\s+Interactions\s+and\s+Flows",  # User Interactions subsection
    r"###\s+Data\s+Handling",  # Data Handling subsection
    r"###\s+Edge\s+Cases",  # Edge Cases subsection
    r"##\s+Acceptance\s+Criteria",  # Acceptance Criteria
    r"##\s+Technical\s+Notes",  # Technical Notes (optional but present)
]

# Required elements in Core Features
# These should appear in sub-sections (#### Feature: ...) under Core Features
CORE_FEATURE_ELEMENTS = [
    r"Feature:\s+",  # Feature name with colon (#### Feature: ...)
    r"Description",  # Description field
    r"Inputs",  # Inputs field
    r"Outputs",  # Outputs field
    r"Behavior",  # Behavior field
]

# Required elements in Acceptance Criteria
AC_ELEMENTS = [
    r"AC-\d+",  # Acceptance criterion ID
    r"\[",  # Checkbox (can be [x], [ ], etc.)
]


# =============================================================================
# Test Fixtures
# =============================================================================

@pytest.fixture
def architect_prompt_path():
    """Return the path to the architect prompt file."""
    return Path(__file__).parent.parent / ".vsc" / "prompts" / "architect-v1.0.md"


@pytest.fixture
def architect_prompt_content(architect_prompt_path):
    """Return the content of the architect prompt."""
    if not architect_prompt_path.exists():
        pytest.fail(f"Architect prompt not found at {architect_prompt_path}")
    return architect_prompt_path.read_text()


# =============================================================================
# Prompt Content Tests
# =============================================================================

class TestArchitectPromptContent:
    """Tests for the Architect agent prompt content."""

    def test_prompt_file_exists(self, architect_prompt_path):
        """Verify the architect prompt file exists."""
        assert architect_prompt_path.exists(), (
            f"Architect prompt not found at {architect_prompt_path}"
        )

    def test_prompt_has_version(self, architect_prompt_content):
        """Verify the prompt has a version identifier."""
        assert re.search(r"\*\*Version:\*\*\s*\d+\.\d+", architect_prompt_content), (
            "Prompt should have a semantic version (e.g., **Version:** 1.0)"
        )

    def test_prompt_defines_role(self, architect_prompt_content):
        """Verify the prompt defines the agent role."""
        assert "Architect Agent" in architect_prompt_content, (
            "Prompt should identify the agent as Architect Agent"
        )

    def test_prompt_specifies_required_sections(self, architect_prompt_content):
        """Verify the prompt specifies all required SPEC.md sections."""
        for section in ["Overview", "Functionality Specification", "Acceptance Criteria"]:
            assert section in architect_prompt_content, (
                f"Prompt should reference required section: {section}"
            )

    def test_prompt_includes_core_feature_elements(self, architect_prompt_content):
        """Verify the prompt specifies required Core Features elements."""
        for element in ["Feature name", "Description", "Inputs", "Outputs", "Behavior"]:
            assert element in architect_prompt_content, (
                f"Prompt should reference Core Features element: {element}"
            )

    def test_prompt_specifies_edge_cases(self, architect_prompt_content):
        """Verify the prompt requires Edge Cases section."""
        assert "Edge Cases" in architect_prompt_content, (
            "Prompt should require Edge Cases section in SPEC.md"
        )

    def test_prompt_requires_testable_acceptance_criteria(self, architect_prompt_content):
        """Verify acceptance criteria must be testable."""
        assert "testable" in architect_prompt_content.lower(), (
            "Prompt should require acceptance criteria to be testable"
        )

    def test_prompt_specifies_handoff_document(self, architect_prompt_content):
        """Verify a handoff document format is specified."""
        assert "handoff" in architect_prompt_content.lower(), (
            "Prompt should specify a handoff document format"
        )

    def test_prompt_includes_logging_requirement(self, architect_prompt_content):
        """Verify logging is required."""
        assert "log" in architect_prompt_content.lower(), (
            "Prompt should require logging of actions"
        )


# =============================================================================
# Golden SPEC.md Validation Tests
# =============================================================================

def validate_spec_content(content: str) -> tuple[bool, list[str]]:
    """
    Validate that a SPEC.md contains all required sections and elements.
    
    Returns:
        Tuple of (is_valid, list_of_errors)
    """
    errors = []
    
    # Check required sections exist
    for section_pattern in SPEC_REQUIRED_SECTIONS:
        if not re.search(section_pattern, content, re.MULTILINE | re.IGNORECASE):
            errors.append(f"Missing required section matching: {section_pattern}")
    
    # Check Core Features has required elements
    # We look for the whole section from "### Core Features" to "## " (next H2) or end
    core_features_pattern = r"### Core Features.*?(?=^## |\Z)"
    core_features_match = re.search(
        core_features_pattern,
        content,
        re.DOTALL | re.IGNORECASE | re.MULTILINE
    )
    if core_features_match:
        core_features_content = core_features_match.group(0)
        for element in CORE_FEATURE_ELEMENTS:
            if not re.search(element, core_features_content, re.IGNORECASE):
                errors.append(f"Core Features missing element: {element}")
    
    # Check Acceptance Criteria format
    ac_match = re.search(
        r"## Acceptance Criteria.*?(?=^## |\Z)",
        content,
        re.DOTALL | re.IGNORECASE | re.MULTILINE
    )
    if ac_match:
        ac_content = ac_match.group(0)
        # Should have table or list format with AC-* IDs
        if not re.search(r"AC-\d+", ac_content):
            errors.append("Acceptance Criteria should use AC-* format (e.g., AC-1, AC-2)")
    
    return len(errors) == 0, errors


def generate_sample_spec() -> str:
    """Generate a sample valid SPEC.md for golden file comparison."""
    return """# Feature: User Authentication

## Overview

This feature implements secure user authentication with email and password.
Users can register, login, and logout. Passwords are hashed using bcrypt.

## Functionality Specification

### Core Features

#### Feature: User Registration
- **Description:** Allows new users to create an account with email and password
- **Inputs:** email (string), password (string)
- **Outputs:** User object with id, email, created_at
- **Behavior:**
  - Validates email format
  - Validates password strength (min 8 chars, 1 uppercase, 1 number)
  - Hashes password before storage
  - Returns user object on success
  - Returns error on invalid input

#### Feature: User Login
- **Description:** Authenticates existing users
- **Inputs:** email (string), password (string)
- **Outputs:** Authentication token (string)
- **Behavior:**
  - Looks up user by email
  - Verifies password against hash
  - Returns token on success
  - Returns error on invalid credentials

### User Interactions and Flows

1. **Registration Flow:**
   - User submits email and password
   - System validates input
   - System creates user account
   - User receives confirmation

2. **Login Flow:**
   - User submits email and password
   - System authenticates
   - User receives auth token

### Data Handling

- Users stored in PostgreSQL `users` table
- Passwords hashed with bcrypt (cost factor 12)
- Auth tokens are JWT with 24h expiry
- User email is unique, case-insensitive

### Edge Cases

1. **Empty email:** Return validation error
2. **Invalid email format:** Return validation error  
3. **Weak password:** Return validation error
4. **Duplicate email:** Return conflict error
5. **Invalid login:** Return unauthorized error
6. **Expired token:** Return unauthorized error

## Acceptance Criteria

| Criterion | Testable Outcome |
|-----------|------------------|
| AC-1 | [ ] User can register with valid email/password |
| AC-2 | [ ] Registration fails with invalid email |
| AC-3 | [ ] Registration fails with weak password |
| AC-4 | [ ] User can login with valid credentials |
| AC-5 | [ ] Login fails with wrong password |
| AC-6 | [ ] Login fails with non-existent email |
| AC-7 | [ ] Auth token expires after 24 hours |
| AC-8 | [ ] Duplicate email returns conflict error |

## Technical Notes

- Use bcrypt library for password hashing
- Use PyJWT for token generation
- Database connection pooling via SQLAlchemy
"""


class TestSpecStructure:
    """Tests for SPEC.md structure validation."""

    def test_validate_spec_detects_missing_sections(self):
        """validate_spec_content should detect missing sections."""
        incomplete_spec = """# Feature: Test Feature

## Overview
This is a test.

## Functionality Specification

### Core Features
Some features here.
"""
        is_valid, errors = validate_spec_content(incomplete_spec)
        assert not is_valid, "Should detect missing sections"
        assert len(errors) > 0, "Should return error messages"

    def test_validate_spec_accepts_complete_spec(self):
        """validate_spec_content should accept a complete valid SPEC."""
        valid_spec = generate_sample_spec()
        is_valid, errors = validate_spec_content(valid_spec)
        assert is_valid, f"Valid spec should pass: {errors}"
        assert len(errors) == 0, "Should have no errors"

    def test_validate_spec_detects_missing_core_feature_elements(self):
        """Should detect missing elements in Core Features."""
        spec_missing_elements = """# Feature: Test Feature

## Overview
Test overview.

## Functionality Specification

### Core Features

#### Feature: Test
- **Description:** Test desc
Missing: Inputs, Outputs, Behavior sections.
"""
        is_valid, errors = validate_spec_content(spec_missing_elements)
        assert not is_valid, "Should detect missing Core Feature elements"

    def test_validate_spec_detects_missing_ac_format(self):
        """Should detect missing or malformed Acceptance Criteria."""
        spec_missing_ac = """# Feature: Test Feature

## Overview
Test overview.

## Functionality Specification

### Core Features
- Feature: Test
  - Description: Test

### Edge Cases
- Edge case 1

## Acceptance Criteria

Some criteria without proper format.
"""
        is_valid, errors = validate_spec_content(spec_missing_ac)
        assert not is_valid, "Should detect missing AC-* format"


class TestGoldenFileComparison:
    """Tests comparing generated spec against golden template."""

    def test_sample_spec_matches_required_structure(self):
        """The sample spec should have all required sections."""
        sample = generate_sample_spec()
        
        # Check all required sections present
        for pattern in SPEC_REQUIRED_SECTIONS:
            assert re.search(pattern, sample, re.MULTILINE | re.IGNORECASE), (
                f"Sample spec missing section matching: {pattern}"
            )

    def test_sample_spec_core_features_have_all_elements(self):
        """Core Features section should have all required elements."""
        sample = generate_sample_spec()
        
        core_features_match = re.search(
            r"### Core Features.*?(?=^## |\Z)",
            sample,
            re.DOTALL | re.IGNORECASE | re.MULTILINE
        )
        assert core_features_match, "Sample should have Core Features section"
        
        core_content = core_features_match.group(0)
        for element in CORE_FEATURE_ELEMENTS:
            assert re.search(element, core_content, re.IGNORECASE), (
                f"Core Features should have element: {element}"
            )

    def test_sample_spec_acceptance_criteria_in_table_format(self):
        """Acceptance Criteria should use table format with AC-* IDs."""
        sample = generate_sample_spec()
        
        # Should have table format (| ... |)
        assert re.search(r"\|.*?\|", sample), (
            "Acceptance Criteria should use table format"
        )
        
        # Should have AC-* IDs
        assert re.search(r"AC-\d+", sample), (
            "Acceptance Criteria should use AC-* format"
        )

    def test_sample_spec_edge_cases_section_not_empty(self):
        """Edge Cases section should not be empty."""
        sample = generate_sample_spec()
        
        edge_cases_match = re.search(
            r"###\s+Edge\s+Cases(.*?)(?=###|\Z)",
            sample,
            re.DOTALL | re.IGNORECASE
        )
        assert edge_cases_match, "Sample should have Edge Cases section"
        
        edge_content = edge_cases_match.group(1).strip()
        assert len(edge_content) > 10, (
            "Edge Cases section should not be empty"
        )


class TestArchitectPromptVsSpecRequirements:
    """Tests verifying the prompt actually requires what the spec needs."""

    def test_prompt_requires_feature_name_section(self, architect_prompt_content):
        """Prompt should require Feature Name section in SPEC."""
        assert "Feature Name" in architect_prompt_content, (
            "Prompt should require Feature Name section"
        )

    def test_prompt_requires_overview_section(self, architect_prompt_content):
        """Prompt should require Overview section in SPEC."""
        assert "Overview" in architect_prompt_content, (
            "Prompt should require Overview section"
        )

    def test_prompt_requires_functionality_specification(self, architect_prompt_content):
        """Prompt should require Functionality Specification section."""
        assert "Functionality Specification" in architect_prompt_content, (
            "Prompt should require Functionality Specification"
        )

    def test_prompt_requires_acceptance_criteria(self, architect_prompt_content):
        """Prompt should require Acceptance Criteria section."""
        assert "Acceptance Criteria" in architect_prompt_content, (
            "Prompt should require Acceptance Criteria"
        )

    def test_prompt_requires_user_interactions(self, architect_prompt_content):
        """Prompt should require User Interactions section."""
        assert "User Interactions" in architect_prompt_content, (
            "Prompt should require User Interactions and Flows"
        )

    def test_prompt_requires_data_handling(self, architect_prompt_content):
        """Prompt should require Data Handling section."""
        assert "Data Handling" in architect_prompt_content, (
            "Prompt should require Data Handling"
        )

    def test_prompt_requires_edge_cases(self, architect_prompt_content):
        """Prompt should require Edge Cases section."""
        assert "Edge Cases" in architect_prompt_content, (
            "Prompt should require Edge Cases section"
        )


# =============================================================================
# Integration Test (requires actual agent - marked skip by default)
# =============================================================================

@pytest.mark.skip(reason="Requires actual LLM API call - run manually")
class TestArchitectAgentWithLLM:
    """Integration tests requiring actual LLM interaction."""

    @pytest.fixture
    def minimax_api_key(self):
        """Get MiniMax API key from environment."""
        key = os.environ.get("OPENAI_API_KEY") or os.environ.get("ANTHROPIC_API_KEY")
        if not key:
            pytest.skip("API key not available")
        return key

    @pytest.mark.asyncio
    async def test_architect_agent_produces_valid_spec(self, minimax_api_key):
        """
        Test that the Architect agent produces a valid SPEC.md.
        
        This test requires the actual LLM API and is skipped by default.
        Run manually with: pytest tests/test_architect_prompts.py -v -k test_architect_agent
        """
        import asyncio
        from agent_framework import Agent
        from agent_framework_anthropic import AnthropicClient
        from anthropic import AsyncAnthropic
        
        # Create client
        anthropic = AsyncAnthropic(
            api_key=minimax_api_key,
            base_url="https://api.minimax.io/anthropic",
        )
        client = AnthropicClient(anthropic_client=anthropic, model="MiniMax-M2.7")
        
        # Create architect agent
        architect_prompt = (Path(__file__).parent.parent / ".vsc" / "prompts" / "architect-v1.0.md").read_text()
        agent = client.as_agent(
            name="architect",
            instructions=architect_prompt,
            tools=[]  # Simplified for test
        )
        
        # Run agent
        result = await agent.run(
            message="""Create a SPEC.md for a simple calculator with:
            - add(a: int, b: int) -> int
            - subtract(a: int, b: int) -> int
            - multiply(a: int, b: int) -> int
            - divide(a: int, b: int) -> float (raises on division by zero)
            """
        )
        
        # Extract SPEC.md content from response
        spec_content = result  # Depends on actual response format
        
        # Validate
        is_valid, errors = validate_spec_content(spec_content)
        assert is_valid, f"Agent produced invalid SPEC.md: {errors}"


# =============================================================================
# Main Entry Point
# =============================================================================

if __name__ == "__main__":
    exit_code = pytest.main([__file__, "-v", "--tb=short"])
    sys.exit(exit_code)
