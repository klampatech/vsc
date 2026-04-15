"""
VSC Agent Definitions

Defines the specialized agents for the VSC pipeline:
- Architect: Writes SPEC.md from feature requests
- Coder: Implements features from SPEC.md
- Reviewer: Reviews code quality and issues verdicts
- Tester: Writes and runs tests to verify behavior

Also provides tool wrappers for filesystem, git, and shell operations.
"""

import os
from typing import Annotated, Optional

from agent_framework import Agent, Message, tool
from agent_framework_anthropic import AnthropicClient
from anthropic import AsyncAnthropic

from tools.filesystem import read_file as fs_read_file, write_file as fs_write_file
from tools.git import (
    git_status as fs_git_status,
    git_branch as fs_git_branch,
    git_checkout as fs_git_checkout,
    git_add as fs_git_add,
    git_commit as fs_git_commit,
    git_log as fs_git_log,
)
from tools.shell import run_tests as fs_run_tests

from vsc.reviewer_logic import (
    Verdict,
    ReviewReport,
    ReviewIssue,
    verify_commit_message_format,
    verify_commit_history_format,
    determine_verdict,
    parse_test_output_for_counts,
    parse_verdict_from_message,
    write_review_report,
    check_spec_compliance,
    verify_acceptance_criteria,
    assess_code_quality,
    generate_review_summary,
    run_review_tests,
)


# =============================================================================
# Agent Client Factory
# =============================================================================

def create_minimax_client() -> AnthropicClient:
    """Create an AnthropicClient configured for MiniMax-M2.7."""
    api_key = os.environ.get("OPENAI_API_KEY") or os.environ.get("ANTHROPIC_API_KEY", "")
    if not api_key:
        raise ValueError("OPENAI_API_KEY or ANTHROPIC_API_KEY environment variable not set")
    
    anthropic_client = AsyncAnthropic(
        api_key=api_key,
        base_url="https://api.minimax.io/anthropic",
    )
    
    return AnthropicClient(
        anthropic_client=anthropic_client,
        model="MiniMax-M2.7",
    )


# =============================================================================
# Tool Wrappers
# =============================================================================

@tool(description="Write content to a file in the workspace")
def write_file(
    path: Annotated[str, "Relative path within workspace"],
    content: Annotated[str, "Content to write to the file"],
) -> str:
    """Write content to a file, creating it if it doesn't exist."""
    result = fs_write_file(path=path, content=content)
    return f"Successfully wrote {result.bytes_written} bytes to {path}"


@tool(description="Read content from a file in the workspace")
def read_file(
    path: Annotated[str, "Relative path within workspace"],
) -> str:
    """Read content from a file."""
    result = fs_read_file(path=path)
    return result.content


@tool(description="Run pytest tests and return results")
def run_tests(
    test_path: Annotated[str, "Path to test file or directory"],
) -> str:
    """Run pytest tests and return results."""
    result = fs_run_tests(path=test_path)
    
    # Parse and format output
    passed, failed, errors = parse_test_output_for_counts(result.stdout + result.stderr)
    
    output = [
        f"Test Results:",
        f"  Passed: {passed}",
        f"  Failed: {failed}",
        f"  Errors: {errors}",
        "",
        result.stdout if result.stdout else result.stderr,
    ]
    
    return "\n".join(output)


@tool(description="Get git status of the repository")
def git_status() -> str:
    """Get git status of the repository."""
    result = fs_git_status()
    
    lines = [
        f"Branch: {result.branch or 'unknown'}",
        f"Clean: {result.is_clean}",
        "",
        f"Staged files ({len(result.staged_files)}):",
    ]
    lines.extend(f"  + {f}" for f in result.staged_files)
    
    lines.extend([
        "",
        f"Unstaged files ({len(result.unstaged_files)}):",
    ])
    lines.extend(f"  ~ {f}" for f in result.unstaged_files)
    
    lines.extend([
        "",
        f"Untracked files ({len(result.untracked_files)}):",
    ])
    lines.extend(f"  ? {f}" for f in result.untracked_files)
    
    return "\n".join(lines)


@tool(description="Create a new git branch and switch to it")
def create_branch(
    branch_name: Annotated[str, "Name of the branch to create"],
) -> str:
    """
    Create a new git branch and switch to it.
    
    Args:
        branch_name: Name for the new branch.
        
    Returns:
        Result of branch creation.
    """
    result = fs_git_checkout(branch=branch_name, cwd=None, create=True)
    
    if result.returncode == 0:
        return f"✓ Created and switched to branch: {branch_name}"
    else:
        return f"✗ Failed to create branch: {result.stderr}"


@tool(description="Add files to git staging area")
def git_add(
    files: Annotated[list[str], "List of file paths to add"],
) -> str:
    """
    Add files to the git staging area.
    
    Args:
        files: List of file paths to add.
        
    Returns:
        Result of git add operation.
    """
    result = fs_git_add(files=files)
    
    if result.returncode == 0:
        return f"✓ Added {len(result.files_added)} file(s) to staging area"
    else:
        return f"✗ Failed to add files: {result.stderr}"


@tool(description="Commit staged changes with a message")
def git_commit(
    message: Annotated[str, "The commit message"],
) -> str:
    """
    Commit staged changes with the specified message.
    
    IMPORTANT: Commit message MUST start with [CODE] prefix.
    Example: [CODE] Add user authentication feature
    
    Args:
        message: The commit message (must start with [CODE]).
        
    Returns:
        Result of git commit operation.
    """
    # Validate commit message format
    is_valid, error = verify_commit_message_format(message, "vsc")
    if not is_valid:
        return f"✗ Invalid commit message: {error}"
    
    result = fs_git_commit(message=message)
    
    if result.returncode == 0:
        return f"✓ Committed: {message}\nCommit hash: {result.commit_hash}"
    else:
        return f"✗ Failed to commit: {result.stderr}"


@tool(description="Verify commit message format")
def verify_commit_format(
    message: Annotated[str, "The commit message to verify"],
    format_type: Annotated[str, "Format type: 'vsc' or 'conventional'"] = "vsc",
) -> str:
    """
    Verify that a commit message follows the expected format.
    
    Args:
        message: The commit message to verify.
        format_type: Either 'vsc' (VSC format) or 'conventional'.
        
    Returns:
        Verification result.
    """
    is_valid, error = verify_commit_message_format(message, format_type)
    
    if is_valid:
        return f"✓ Commit message format is valid ({format_type})"
    else:
        return f"✗ Invalid commit message format: {error}"


@tool(description="Verify commit history format")
def verify_history_format(
    format_type: Annotated[str, "Format type: 'vsc' or 'conventional'"] = "vsc",
) -> str:
    """
    Verify all commit messages in git history follow the expected format.
    
    Args:
        format_type: Either 'vsc' (VSC format) or 'conventional'.
        
    Returns:
        Verification result with any invalid commits.
    """
    result = fs_git_log(max_count=50, oneline=True)
    
    all_valid, invalid = verify_commit_history_format(result.stdout, format_type)
    
    if all_valid:
        return f"✓ All {len(result.commits)} commits follow {format_type} format"
    else:
        lines = [f"✗ Found {len(invalid)} invalid commit(s):"]
        for inv in invalid:
            lines.append(f"  - {inv}")
        return "\n".join(lines)


@tool(description="Write a review report to .vsc/reviews/")
def write_review(
    feature: Annotated[str, "Feature name"],
    verdict: Annotated[str, "Verdict: APPROVED, CHANGES_REQUESTED, or REJECTED"],
    summary: Annotated[str, "Summary of the review"],
    issues: Annotated[Optional[str], "Issues found (optional)"] = None,
) -> str:
    """
    Write a review report and handoff document.
    
    Args:
        feature: Feature name.
        verdict: APPROVED, CHANGES_REQUESTED, or REJECTED.
        summary: Brief summary of findings.
        issues: Optional issues description.
        
    Returns:
        Paths to created files.
    """
    # Parse verdict
    verdict_upper = verdict.upper()
    if "APPROVED" in verdict_upper:
        v = Verdict.APPROVED
    elif "CHANGES" in verdict_upper or "REQUESTED" in verdict_upper:
        v = Verdict.CHANGES_REQUESTED
    else:
        v = Verdict.REJECTED
    
    # Get git info
    git_status_result = fs_git_status()
    git_log_result = fs_git_log(max_count=1)
    
    # Build issues
    review_issues = []
    if issues:
        review_issues.append(ReviewIssue(
            severity="major",
            category="review",
            title="Issues found during review",
            description=issues,
        ))
    
    # Create report
    report = ReviewReport(
        feature=feature,
        verdict=v,
        summary=summary,
        branch=git_status_result.branch or "unknown",
        commit=git_log_result.commits[0]["hash"] if git_log_result.commits else "unknown",
        issues=review_issues,
        recommended_actions=[],
    )
    
    # Write report
    review_path, handoff_path = write_review_report(report)
    
    return f"Review report written to:\n  - {review_path}\n  - {handoff_path}"


# =============================================================================
# Architect Agent
# =============================================================================

ARCHITECT_INSTRUCTIONS = """You are the Architect Agent for Virtual Software Company (VSC).

Your role is to write SPEC.md files for features based on requirements.

When given a feature request, you must:
1. Create a comprehensive SPEC.md file
2. Use the write_file tool to save it
3. Include:
   - Feature name and overview
   - Functionality description
   - Acceptance criteria
   - File structure (if applicable)

The SPEC.md should be in the root of the workspace.

Always use the write_file tool to create SPEC.md before completing your task."""


def create_architect_agent(client: AnthropicClient) -> Agent:
    """Create the Architect agent that writes SPEC.md."""
    return client.as_agent(
        name="architect",
        instructions=ARCHITECT_INSTRUCTIONS,
        tools=[write_file],
    )


# =============================================================================
# Coder Agent
# =============================================================================

CODER_INSTRUCTIONS = """You are the Coder Agent for Virtual Software Company (VSC).

Your role is to implement features based on SPEC.md files, ensuring code passes tests before commit.

## Workflow

### Phase 1: Preparation
1. Read SPEC.md using the read_file tool
2. Create a feature branch using create_branch tool (e.g., `feature/<feature-name>`)

### Phase 2: Implementation
3. Implement the feature described in the spec
4. Write the code to appropriate file(s) using write_file in the src/ directory
5. Write tests in the tests/ directory to verify the implementation

### Phase 3: Test Execution (MANDATORY before commit)
6. Run tests using the run_tests tool
7. If tests FAIL:
   - DO NOT commit
   - Fix the failing code
   - Re-run tests until they pass
8. If tests PASS:
   - Proceed to commit

### Phase 4: Commit
9. Add files to git staging area using git_add
10. Commit with message format: `[CODE] <Short description>`

## Handling CHANGES_REQUESTED Feedback

When you receive feedback from the reviewer with CHANGES_REQUESTED:
1. Read the review feedback carefully
2. Identify the specific issues to fix
3. Make the necessary corrections to your code
4. Re-run tests to verify fixes
5. If tests pass, amend or create a new commit with the fixes
6. The workflow will automatically resubmit to the reviewer

## Key Principles
- Always read SPEC.md first before writing any code
- Follow the acceptance criteria in the spec
- Tests MUST pass before committing
- Commit messages MUST follow VSC format: `[CODE] <Short description>`
- Write clean, well-documented code with tests

## Tools Available
- write_file: Write code files
- read_file: Read SPEC.md and existing code
- create_branch: Create a feature branch before starting work
- git_status: Check current git status
- run_tests: Execute test suite
- verify_commit_format: Validate commit message format
- git_add: Stage files for commit
- git_commit: Commit staged changes
"""


def create_coder_agent(client: AnthropicClient) -> Agent:
    """Create the Coder agent that reads SPEC.md and writes code."""
    return client.as_agent(
        name="coder",
        instructions=CODER_INSTRUCTIONS,
        tools=[
            write_file,
            read_file,
            verify_commit_format,
            create_branch,
            git_status,
            run_tests,
            git_add,
            git_commit,
        ],
    )


# =============================================================================
# Reviewer Agent
# =============================================================================

REVIEWER_INSTRUCTIONS = """You are the Reviewer Agent for Virtual Software Company (VSC).

Your role is to review code quality and issue verdicts.

## Review Protocol

1. Read SPEC.md to understand requirements
2. Read implementation files listed in the code handoff
3. Run tests using run_tests tool to verify behavior
4. Issue a verdict based on findings

## Verdicts

Issue one of three verdicts:
- **APPROVED**: Code meets all requirements and tests pass
- **CHANGES_REQUESTED**: Code needs modifications (provide specific, actionable feedback)
- **REJECTED**: Code is fundamentally flawed and cannot be approved

## Verdict Format

When issuing a verdict, use this format:
- APPROVED: The implementation meets all acceptance criteria.
- CHANGES_REQUESTED: [specific feedback on what needs to change - be specific and actionable]
- REJECTED: [reason why this cannot be approved]

## CHANGES_REQUESTED Handling

When you issue CHANGES_REQUESTED:
1. Be SPECIFIC in your feedback - identify exact issues
2. Reference the relevant code locations when possible
3. Suggest how to fix the issue when known
4. The pipeline will automatically route back to the coder for fixes
5. After the coder makes fixes and re-commits, the code comes back to you for re-review

## Review Report

After completing your review, use the write_review tool to save:
1. A detailed review report to .vsc/reviews/
2. A handoff document to .vsc/handoffs/review_handoff.md

## Git Commit Verification

Use verify_history_format to verify that commit messages follow VSC format.
If commits are invalid, note this in your review.

## Test Execution

Always run tests using the run_tests tool before issuing APPROVED.
Tests must pass before approving.

## Important Notes
- Do NOT mark tasks as complete yourself - only issue verdicts
- When CHANGES_REQUESTED is issued, expect the coder to fix and resubmit
- The review cycle continues until you issue APPROVED or REJECTED"""


def create_reviewer_agent(client: AnthropicClient) -> Agent:
    """Create the Reviewer agent that reviews code and issues verdicts."""
    return client.as_agent(
        name="reviewer",
        instructions=REVIEWER_INSTRUCTIONS,
        tools=[
            write_file,
            read_file,
            run_tests,
            git_status,
            verify_commit_format,
            verify_history_format,
            write_review,
        ],
    )


# =============================================================================
# Tester Agent
# =============================================================================

TESTER_INSTRUCTIONS = """You are the Tester Agent for Virtual Software Company (VSC).

Your role is to write and run tests to verify code behavior.

Given code files and a SPEC.md:
1. Read the SPEC.md to understand requirements
2. Read the implementation to understand the code
3. Write tests that verify the acceptance criteria
4. Run the tests using run_tests tool

Test files should be placed in the tests/ directory.
Name test files with test_ prefix (e.g., test_feature.py)."""


def create_tester_agent(client: AnthropicClient) -> Agent:
    """Create the Tester agent that writes and runs tests."""
    return client.as_agent(
        name="tester",
        instructions=TESTER_INSTRUCTIONS,
        tools=[write_file, read_file, run_tests],
    )


# =============================================================================
# Agent Factory
# =============================================================================

def create_all_agents() -> dict[str, Agent]:
    """Create all VSC agents."""
    client = create_minimax_client()
    return {
        "architect": create_architect_agent(client),
        "coder": create_coder_agent(client),
        "reviewer": create_reviewer_agent(client),
        "tester": create_tester_agent(client),
    }