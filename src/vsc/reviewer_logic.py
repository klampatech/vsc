"""
VSC Reviewer Logic

Implements the verdict logic, review report generation, and git commit message
verification for the Reviewer Agent.

Verdicts:
- APPROVED: Code meets requirements
- CHANGES_REQUESTED: Code needs modifications
- REJECTED: Code is fundamentally flawed

Review reports are written to:
- .vsc/reviews/review-<feature>-<timestamp>.md
- .vsc/handoffs/review_handoff.md
"""

import re
import uuid
from dataclasses import dataclass, field
from datetime import datetime, timezone
from enum import Enum
from pathlib import Path
from typing import Optional

from vsc_config import REVIEWS_DIR, HANDOFFS_DIR, WORKSPACE_DIR


class Verdict(Enum):
    """Review verdict types."""
    APPROVED = "APPROVED"
    CHANGES_REQUESTED = "CHANGES_REQUESTED"
    REJECTED = "REJECTED"
    PENDING = "PENDING"


@dataclass
class ReviewIssue:
    """A single issue found during review."""
    severity: str  # "critical", "major", "minor"
    category: str  # "spec_violation", "code_quality", "test_coverage", "security"
    title: str
    description: str
    location: Optional[str] = None  # File:line or file:function
    suggestion: Optional[str] = None


@dataclass
class ReviewReport:
    """Complete review report data structure."""
    feature: str
    reviewer: str = "Reviewer Agent"
    timestamp: str = field(default_factory=lambda: datetime.now(timezone.utc).isoformat())
    branch: str = ""
    commit: str = ""
    verdict: Verdict = Verdict.PENDING
    
    # Section data
    summary: str = ""
    spec_compliance: list[dict] = field(default_factory=list)
    acceptance_criteria: list[dict] = field(default_factory=list)
    test_results: str = ""
    code_quality: list[dict] = field(default_factory=list)
    
    # Issues found
    issues: list[ReviewIssue] = field(default_factory=list)
    
    # Recommended actions (for CHANGES_REQUESTED)
    recommended_actions: list[str] = field(default_factory=list)
    
    # Routing
    next_agent: str = "Coordinator"
    status: str = "PENDING"


# =============================================================================
# Git Commit Message Format Verification
# =============================================================================

# Standard commit message format (Conventional Commits)
COMMIT_MESSAGE_PATTERN = re.compile(
    r"^(feat|fix|docs|style|refactor|test|chore|perf|ci|build|revert)(\([a-zA-Z0-9_-]+\))?!?:\s+.{1,72}$",
    re.MULTILINE
)

# VSC-specific format from coder prompt
VSC_COMMIT_PATTERN = re.compile(
    r"^\[CODE\]\s+.+$",
    re.MULTILINE
)


class CommitMessageFormatError(Exception):
    """Raised when commit message format is invalid."""
    pass


def verify_commit_message_format(
    message: str,
    format_type: str = "vsc"
) -> tuple[bool, Optional[str]]:
    """
    Verify that a commit message follows the expected format.
    
    Args:
        message: The commit message to verify.
        format_type: Either "vsc" (VSC format) or "conventional" (Conventional Commits).
        
    Returns:
        Tuple of (is_valid, error_message).
    """
    if not message or not message.strip():
        return False, "Commit message cannot be empty"
    
    lines = message.strip().split("\n")
    first_line = lines[0] if lines else ""
    
    if format_type == "vsc":
        # VSC format: [CODE] <Short description>
        if not first_line.startswith("[CODE]"):
            return False, "Commit message must start with '[CODE]' prefix"
        
        if len(first_line) < 7:  # "[CODE] " is 7 chars
            return False, "Commit message too short after '[CODE]' prefix"
        
        # Check first line length (72 char recommendation)
        if len(first_line) > 72:
            return False, f"First line exceeds 72 characters ({len(first_line)} chars)"
        
        return True, None
        
    elif format_type == "conventional":
        # Conventional Commits format
        if not COMMIT_MESSAGE_PATTERN.match(first_line):
            return False, (
                "Commit message must follow Conventional Commits format: "
                "<type>(<scope>)!: <description>\n"
                "Types: feat, fix, docs, style, refactor, test, chore, perf, ci, build, revert"
            )
        return True, None
    
    return True, None


def verify_commit_history_format(
    log_output: str,
    format_type: str = "vsc"
) -> tuple[bool, list[str]]:
    """
    Verify all commit messages in a git log output follow the expected format.
    
    Args:
        log_output: Output from `git log --oneline` or similar.
        format_type: Either "vsc" or "conventional".
        
    Returns:
        Tuple of (all_valid, list of invalid commit messages).
    """
    invalid = []
    
    for line in log_output.strip().splitlines():
        if not line.strip():
            continue
        
        # Extract commit message (everything after the hash)
        parts = line.split(None, 1)
        if len(parts) < 2:
            continue
        
        commit_msg = parts[1]
        is_valid, error = verify_commit_message_format(commit_msg, format_type)
        
        if not is_valid:
            invalid.append(f"{parts[0]}: {error}")
    
    return len(invalid) == 0, invalid


# =============================================================================
# Review Report Generation
# =============================================================================

def generate_review_report_path(feature: str) -> Path:
    """Generate a unique path for a review report."""
    timestamp = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
    safe_feature = re.sub(r"[^a-zA-Z0-9_-]", "_", feature)[:50]
    filename = f"review-{safe_feature}-{timestamp}.md"
    return REVIEWS_DIR / filename


def generate_review_report_content(report: ReviewReport) -> str:
    """Generate markdown content for a review report."""
    lines = [
        "# Code Review Report",
        "",
        f"**Feature:** {report.feature}",
        f"**Reviewer:** {report.reviewer}",
        f"**Date:** {report.timestamp}",
        f"**Code Branch:** {report.branch}",
        f"**Commit:** {report.commit}",
        "",
        "## Verdict",
        "",
        f"**[{report.verdict.value}]**",
        "",
        "## Summary",
        "",
        report.summary,
        "",
    ]
    
    # Spec Compliance Table
    if report.spec_compliance:
        lines.extend([
            "## Spec Compliance",
            "",
            "| Requirement | Status | Notes |",
            "|------------|--------|-------|",
        ])
        for item in report.spec_compliance:
            status = "✅" if item.get("status") == "pass" else "❌"
            lines.append(f"| {item.get('requirement', '')} | {status} | {item.get('notes', '')} |")
        lines.append("")
    
    # Acceptance Criteria Table
    if report.acceptance_criteria:
        lines.extend([
            "## Acceptance Criteria Verification",
            "",
            "| Criterion | Status | Evidence |",
            "|----------|--------|----------|",
        ])
        for item in report.acceptance_criteria:
            status = "✅" if item.get("status") == "pass" else "❌"
            lines.append(f"| {item.get('criterion', '')} | {status} | {item.get('evidence', '')} |")
        lines.append("")
    
    # Test Results
    if report.test_results:
        lines.extend([
            "## Test Results",
            "",
            "```",
            report.test_results,
            "```",
            "",
        ])
    
    # Code Quality Table
    if report.code_quality:
        lines.extend([
            "## Code Quality",
            "",
            "| Aspect | Status | Notes |",
            "|--------|--------|-------|",
        ])
        for item in report.code_quality:
            status = "✅" if item.get("status") == "pass" else "❌"
            lines.append(f"| {item.get('aspect', '')} | {status} | {item.get('notes', '')} |")
        lines.append("")
    
    # Issues Found
    if report.issues:
        lines.extend(["## Issues Found", ""])
        
        critical = [i for i in report.issues if i.severity == "critical"]
        major = [i for i in report.issues if i.severity == "major"]
        minor = [i for i in report.issues if i.severity == "minor"]
        
        if critical:
            lines.append("### Critical")
            for issue in critical:
                lines.append(f"- **[{issue.category}]** {issue.title}")
                lines.append(f"  - {issue.description}")
                if issue.location:
                    lines.append(f"  - Location: `{issue.location}`")
                if issue.suggestion:
                    lines.append(f"  - Suggestion: {issue.suggestion}")
            lines.append("")
        
        if major:
            lines.append("### Major")
            for issue in major:
                lines.append(f"- **[{issue.category}]** {issue.title}")
                lines.append(f"  - {issue.description}")
                if issue.location:
                    lines.append(f"  - Location: `{issue.location}`")
                if issue.suggestion:
                    lines.append(f"  - Suggestion: {issue.suggestion}")
            lines.append("")
        
        if minor:
            lines.append("### Minor")
            for issue in minor:
                lines.append(f"- **[{issue.category}]** {issue.title}")
                lines.append(f"  - {issue.description}")
            lines.append("")
    
    # Recommended Actions
    if report.recommended_actions:
        lines.extend([
            "## Recommended Actions",
            "",
        ])
        for i, action in enumerate(report.recommended_actions, 1):
            lines.append(f"{i}. {action}")
        lines.append("")
    
    # Handoff Section
    lines.extend([
        "## Handoff",
        "",
        "```",
        f"Next: {report.next_agent}",
        f"Status: {report.status}",
        "```",
    ])
    
    return "\n".join(lines)


def generate_review_handoff_content(report: ReviewReport) -> str:
    """Generate the review handoff document content."""
    verdict_upper = report.verdict.value
    
    if report.verdict == Verdict.CHANGES_REQUESTED:
        status = "CHANGES_REQUESTED"
    elif report.verdict == Verdict.APPROVED:
        status = "APPROVED"
    else:
        status = "REJECTED"
    
    lines = [
        "# Review Handoff",
        "",
        f"**Feature:** {report.feature}",
        f"**Reviewer:** {report.reviewer}",
        f"**Date:** {report.timestamp}",
        f"**Branch:** {report.branch}",
        f"**Commit:** {report.commit}",
        "",
        "## Verdict",
        "",
        f"**{verdict_upper}**",
        "",
        "## Summary",
        "",
        report.summary,
        "",
    ]
    
    # Add key issues if any
    if report.issues:
        lines.extend([
            "## Key Issues",
            "",
        ])
        for issue in report.issues[:5]:  # Top 5 issues
            lines.append(f"- [{issue.severity.upper()}] {issue.title}: {issue.description}")
        lines.append("")
    
    # Routing
    lines.extend([
        "## Routing",
        "",
        f"| Current | Next |",
        f"|---------|------|",
    ])
    
    if report.verdict == Verdict.APPROVED:
        lines.append(f"| Reviewer | Tester |")
    elif report.verdict == Verdict.CHANGES_REQUESTED:
        lines.append(f"| Reviewer | Coder |")
    else:  # REJECTED
        lines.append(f"| Reviewer | Coordinator (Human Escalation) |")
    
    lines.append("")
    lines.extend([
        "## Status",
        "",
        f"`{status}`",
    ])
    
    return "\n".join(lines)


# =============================================================================
# Verdict Determination Logic
# =============================================================================

def determine_verdict(
    spec_compliance: list[dict],
    test_results: tuple[int, int, int],  # (passed, failed, errors)
    code_quality_issues: list[ReviewIssue],
    critical_issues: list[ReviewIssue],
) -> Verdict:
    """
    Determine the review verdict based on collected data.
    
    Args:
        spec_compliance: List of spec compliance checks with 'status' field.
        test_results: Tuple of (passed, failed, errors) test counts.
        code_quality_issues: List of code quality issues.
        critical_issues: List of critical issues (subset of quality issues).
        
    Returns:
        The appropriate Verdict.
    """
    passed, failed, errors = test_results
    
    # REJECTED conditions
    if critical_issues:
        return Verdict.REJECTED
    
    if errors > 0 or failed > 0:
        return Verdict.REJECTED
    
    # Check for failed spec requirements
    failed_requirements = [r for r in spec_compliance if r.get("status") != "pass"]
    if failed_requirements:
        return Verdict.REJECTED
    
    # CHANGES_REQUESTED conditions
    if passed == 0 and (failed > 0 or errors > 0):
        return Verdict.CHANGES_REQUESTED
    
    # If there are significant code quality issues
    major_issues = [i for i in code_quality_issues if i.severity in ("major", "critical")]
    if len(major_issues) > 3:
        return Verdict.CHANGES_REQUESTED
    
    # If tests exist but coverage is low
    if passed == 0 and spec_compliance:
        return Verdict.CHANGES_REQUESTED
    
    # APPROVED conditions
    if passed > 0 and failed == 0 and errors == 0:
        return Verdict.APPROVED
    
    # Default to CHANGES_REQUESTED if uncertain
    return Verdict.CHANGES_REQUESTED


def parse_test_output_for_counts(output: str) -> tuple[int, int, int]:
    """
    Parse pytest output to extract test counts.
    
    Args:
        output: The stdout/stderr from pytest.
        
    Returns:
        Tuple of (passed, failed, errors).
    """
    passed = failed = errors = 0
    
    # Look for patterns like "5 passed" or "1 failed, 2 passed"
    import re
    
    # Find all "N passed" patterns
    for match in re.finditer(r"(\d+)\s+passed", output):
        passed = int(match.group(1))
    
    # Find all "N failed" patterns  
    for match in re.finditer(r"(\d+)\s+failed", output):
        failed = int(match.group(1))
    
    # Find all "N error" patterns (note: "error" vs "errors")
    for match in re.finditer(r"(\d+)\s+error", output):
        errors = int(match.group(1))
    
    return passed, failed, errors


# =============================================================================
# Review Report Writer
# =============================================================================

def write_review_report(report: ReviewReport) -> tuple[Path, Path]:
    """
    Write the review report to disk.
    
    Args:
        report: The ReviewReport to write.
        
    Returns:
        Tuple of (review_report_path, handoff_path).
    """
    # Ensure directories exist
    REVIEWS_DIR.mkdir(parents=True, exist_ok=True)
    HANDOFFS_DIR.mkdir(parents=True, exist_ok=True)
    
    # Write main review report
    review_path = generate_review_report_path(report.feature)
    review_content = generate_review_report_content(report)
    review_path.write_text(review_content)
    
    # Write handoff document
    handoff_path = HANDOFFS_DIR / "review_handoff.md"
    handoff_content = generate_review_handoff_content(report)
    handoff_path.write_text(handoff_content)
    
    return review_path, handoff_path


# =============================================================================
# Verdict from Message Parser
# =============================================================================

def parse_verdict_from_message(message: str) -> tuple[Verdict, Optional[str]]:
    """
    Parse a verdict from a reviewer message.
    
    Expected formats:
    - APPROVED: The implementation meets all acceptance criteria.
    - CHANGES_REQUESTED: [specific feedback]
    - REJECTED: [reason]
    
    Args:
        message: The message from the reviewer.
        
    Returns:
        Tuple of (Verdict, feedback_or_reason).
    """
    message_upper = message.upper().strip()
    
    if message_upper.startswith("APPROVED:"):
        return Verdict.APPROVED, message[len("APPROVED:"):].strip()
    elif message_upper.startswith("APPROVED"):
        return Verdict.APPROVED, None
    elif message_upper.startswith("CHANGES_REQUESTED:"):
        feedback = message[len("CHANGES_REQUESTED:"):].strip()
        return Verdict.CHANGES_REQUESTED, feedback
    elif message_upper.startswith("CHANGES_REQUESTED"):
        return Verdict.CHANGES_REQUESTED, None
    elif message_upper.startswith("REJECTED:"):
        reason = message[len("REJECTED:"):].strip()
        return Verdict.REJECTED, reason
    elif message_upper.startswith("REJECTED"):
        return Verdict.REJECTED, None
    
    # Cannot parse
    return Verdict.PENDING, None


# =============================================================================
# Test Execution Helper
# =============================================================================

def run_review_tests(path: Optional[str] = None) -> tuple[str, int]:
    """
    Run tests for the reviewer.
    
    Args:
        path: Optional path to test file or directory.
        
    Returns:
        Tuple of (test_output, return_code).
    """
    import subprocess
    from vsc_config import TESTS_DIR
    
    test_path = path or str(TESTS_DIR)
    
    try:
        result = subprocess.run(
            ["python", "-m", "pytest", test_path, "-v", "--tb=short"],
            capture_output=True,
            text=True,
            timeout=120,
            cwd=str(WORKSPACE_DIR),
        )
        return result.stdout + result.stderr, result.returncode
    except subprocess.TimeoutExpired:
        return "Test execution timed out after 120 seconds", -1


# =============================================================================
# Spec Compliance Checker
# =============================================================================

def check_spec_compliance(
    spec_content: str,
    implementation_files: list[str],
) -> list[dict]:
    """
    Check implementation against SPEC.md requirements.
    
    Args:
        spec_content: The content of SPEC.md.
        implementation_files: List of file paths to check.
        
    Returns:
        List of compliance check results with 'requirement', 'status', 'notes'.
    """
    results = []
    
    # Extract requirements from SPEC.md
    # Look for patterns like "- [ ]" or "- [x]" or numbered lists
    import re
    
    # Find all bullet points that look like requirements
    requirements = re.findall(r"[-*]\s*\[\s*[xX ]?\s*\]\s*(.+)", spec_content)
    
    # If no checkboxes found, look for "shall", "must", "will" statements
    if not requirements:
        requirements = re.findall(r"\b(?:shall|must|will|should)\s+(.+)", spec_content, re.IGNORECASE)
    
    # For each requirement, check if it's implemented
    for req in requirements[:20]:  # Limit to 20 requirements
        req_clean = req.strip()[:100]  # Truncate for comparison
        
        # Check if requirement text appears in any implementation file
        found = False
        for file_path in implementation_files:
            try:
                full_path = WORKSPACE_DIR / file_path
                if full_path.exists() and full_path.is_file():
                    content = full_path.read_text()
                    if req_clean.lower() in content.lower():
                        found = True
                        break
            except Exception:
                continue
        
        results.append({
            "requirement": req_clean,
            "status": "pass" if found else "fail",
            "notes": "Found in implementation" if found else "Not found in code",
        })
    
    return results


# =============================================================================
# Acceptance Criteria Verification
# =============================================================================

def verify_acceptance_criteria(
    spec_content: str,
    test_output: str,
) -> list[dict]:
    """
    Verify acceptance criteria from SPEC.md.
    
    Args:
        spec_content: The content of SPEC.md.
        test_output: The pytest output.
        
    Returns:
        List of acceptance criteria verification results.
    """
    results = []
    
    import re
    
    # Look for acceptance criteria section
    ac_section = re.search(
        r"##\s*Acceptance Criteria\s*\n(.*?)(?:##\s|$)",
        spec_content,
        re.IGNORECASE | re.DOTALL
    )
    
    if not ac_section:
        return results
    
    # Extract individual criteria
    criteria_text = ac_section.group(1)
    criteria = re.findall(r"\d+\.\s+(.+)|[-*]\s+(.+)", criteria_text)
    
    for crit in criteria[:10]:  # Limit to 10
        crit_text = crit[0] or crit[1]
        crit_clean = crit_text.strip()[:80]
        
        # Check if criterion is verified by tests
        passed = "passed" in test_output.lower()
        
        results.append({
            "criterion": crit_clean,
            "status": "pass" if passed else "unknown",
            "evidence": "Test execution completed" if passed else "No test evidence",
        })
    
    return results


# =============================================================================
# Code Quality Assessment
# =============================================================================

def assess_code_quality(
    files: list[str],
    company_conventions_path: Optional[str] = None,
) -> list[dict]:
    """
    Assess code quality across implementation files.
    
    Args:
        files: List of implementation file paths.
        company_conventions_path: Optional path to company.md.
        
    Returns:
        List of quality assessment results with 'aspect', 'status', 'notes'.
    """
    results = []
    
    # Check each file for quality indicators
    has_type_hints = False
    has_docstrings = False
    has_error_handling = False
    file_count = 0
    
    for file_path in files:
        try:
            full_path = WORKSPACE_DIR / file_path
            if not (full_path.exists() and full_path.is_file()):
                continue
            
            if full_path.suffix not in (".py", ".go", ".ts", ".js"):
                continue
            
            file_count += 1
            content = full_path.read_text()
            
            # Check for type hints (Python)
            if ": str" in content or ": int" in content or "-> " in content:
                has_type_hints = True
            
            # Check for docstrings
            if '"""' in content or "'''" in content:
                has_docstrings = True
            
            # Check for error handling
            if "except" in content or "try:" in content or "catch" in content:
                has_error_handling = True
                
        except Exception:
            continue
    
    results.append({
        "aspect": "Type hints/annotations",
        "status": "pass" if has_type_hints else "fail",
        "notes": f"Found in {file_count} files" if has_type_hints else "No type annotations found",
    })
    
    results.append({
        "aspect": "Documentation",
        "status": "pass" if has_docstrings else "fail",
        "notes": "Docstrings found" if has_docstrings else "No docstrings found",
    })
    
    results.append({
        "aspect": "Error handling",
        "status": "pass" if has_error_handling else "fail",
        "notes": "Error handling found" if has_error_handling else "No error handling found",
    })
    
    return results


# =============================================================================
# Review Summary Generator
# =============================================================================

def generate_review_summary(
    report: ReviewReport,
) -> str:
    """
    Generate a brief summary of the review.
    
    Args:
        report: The completed review report.
        
    Returns:
        A one-paragraph summary string.
    """
    verdict = report.verdict.value
    
    if verdict == "APPROVED":
        summary = (
            f"The implementation for '{report.feature}' has been reviewed and approved. "
            f"All {len(report.spec_compliance)} specification requirements were met, "
            f"and {sum(1 for c in report.acceptance_criteria if c.get('status') == 'pass')} "
            f"acceptance criteria were verified."
        )
    elif verdict == "CHANGES_REQUESTED":
        summary = (
            f"The implementation for '{report.feature}' requires changes. "
            f"{len(report.issues)} issue(s) were identified that need to be addressed "
            f"before the code can be approved."
        )
    else:  # REJECTED
        critical_count = len([i for i in report.issues if i.severity == "critical"])
        summary = (
            f"The implementation for '{report.feature}' has been rejected. "
            f"{critical_count} critical issue(s) prevent this code from being approved. "
            f"Please review the issues below and resubmit after addressing them."
        )
    
    return summary