"""
Tests for VSC Reviewer Logic

Tests verdict determination, commit message format verification,
review report generation, and related functionality.

Run with: python -m pytest tests/test_reviewer_logic.py -v
"""

import os
import sys
import tempfile
from pathlib import Path

import pytest

# Add project root to path
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


# =============================================================================
# Commit Message Format Tests
# =============================================================================

class TestCommitMessageFormat:
    """Tests for commit message format verification."""
    
    def test_valid_vsc_format(self):
        """Test valid VSC format commit message."""
        from vsc.reviewer_logic import verify_commit_message_format
        
        valid_messages = [
            "[CODE] Add new feature",
            "[CODE] Fix login bug",
            "[CODE] Update documentation",
            "[CODE] Refactor code for clarity",
        ]
        
        for msg in valid_messages:
            is_valid, error = verify_commit_message_format(msg, "vsc")
            assert is_valid, f"Expected '{msg}' to be valid, got: {error}"
    
    def test_invalid_vsc_format_missing_prefix(self):
        """Test VSC format requires [CODE] prefix."""
        from vsc.reviewer_logic import verify_commit_message_format
        
        invalid_messages = [
            "Add new feature",
            "Fix login bug",
            "12345 This is a commit",
        ]
        
        for msg in invalid_messages:
            is_valid, error = verify_commit_message_format(msg, "vsc")
            assert not is_valid, f"Expected '{msg}' to be invalid"
            assert "CODE" in error
    
    def test_invalid_vsc_format_too_long(self):
        """Test VSC format first line max length."""
        from vsc.reviewer_logic import verify_commit_message_format
        
        # Create message > 72 chars
        long_msg = "[CODE] " + "a" * 100
        is_valid, error = verify_commit_message_format(long_msg, "vsc")
        assert not is_valid
        assert "72" in error
    
    def test_valid_conventional_format(self):
        """Test valid Conventional Commits format."""
        from vsc.reviewer_logic import verify_commit_message_format
        
        valid_messages = [
            "feat: add new feature",
            "fix(auth): login bug fix",
            "docs: update readme",
            "refactor!: breaking change",
        ]
        
        for msg in valid_messages:
            is_valid, error = verify_commit_message_format(msg, "conventional")
            assert is_valid, f"Expected '{msg}' to be valid, got: {error}"
    
    def test_invalid_conventional_format(self):
        """Test invalid Conventional Commits format."""
        from vsc.reviewer_logic import verify_commit_message_format
        
        invalid_messages = [
            "Add new feature",
            "invalid format",
            "random text",
        ]
        
        for msg in invalid_messages:
            is_valid, error = verify_commit_message_format(msg, "conventional")
            assert not is_valid, f"Expected '{msg}' to be invalid"
    
    def test_empty_message(self):
        """Test empty commit message is rejected."""
        from vsc.reviewer_logic import verify_commit_message_format
        
        is_valid, error = verify_commit_message_format("", "vsc")
        assert not is_valid
        assert "empty" in error.lower()
        
        is_valid, error = verify_commit_message_format("   ", "vsc")
        assert not is_valid


# =============================================================================
# Commit History Format Tests
# =============================================================================

class TestCommitHistoryFormat:
    """Tests for commit history format verification."""
    
    def test_all_valid_commits(self):
        """Test all valid commits in history."""
        from vsc.reviewer_logic import verify_commit_history_format
        
        log_output = """
abc1234 [CODE] Add new feature
def5678 [CODE] Fix bug in login
9a1b2c3 [CODE] Update docs
        """.strip()
        
        all_valid, invalid = verify_commit_history_format(log_output, "vsc")
        assert all_valid
        assert len(invalid) == 0
    
    def test_some_invalid_commits(self):
        """Test history with some invalid commits."""
        from vsc.reviewer_logic import verify_commit_history_format
        
        log_output = """
abc1234 [CODE] Add new feature
def5678 Invalid commit message
9a1b2c3 [CODE] Update docs
        """.strip()
        
        all_valid, invalid = verify_commit_history_format(log_output, "vsc")
        assert not all_valid
        assert len(invalid) == 1
        assert "def5678" in invalid[0]


# =============================================================================
# Verdict Determination Tests
# =============================================================================

class TestVerdictDetermination:
    """Tests for verdict determination logic."""
    
    def test_approved_when_all_passes(self):
        """Test APPROVED when tests pass and spec compliance."""
        from vsc.reviewer_logic import determine_verdict, Verdict
        
        spec_compliance = [
            {"status": "pass"},
            {"status": "pass"},
        ]
        test_results = (5, 0, 0)  # passed, failed, errors
        code_quality_issues = []
        critical_issues = []
        
        verdict = determine_verdict(
            spec_compliance, test_results, code_quality_issues, critical_issues
        )
        
        assert verdict == Verdict.APPROVED
    
    def test_rejected_with_errors(self):
        """Test REJECTED when tests have errors."""
        from vsc.reviewer_logic import determine_verdict, Verdict
        
        spec_compliance = [{"status": "pass"}]
        test_results = (5, 0, 2)  # passed, failed, errors
        code_quality_issues = []
        critical_issues = []
        
        verdict = determine_verdict(
            spec_compliance, test_results, code_quality_issues, critical_issues
        )
        
        assert verdict == Verdict.REJECTED
    
    def test_rejected_with_failed_tests(self):
        """Test REJECTED when tests fail."""
        from vsc.reviewer_logic import determine_verdict, Verdict
        
        spec_compliance = [{"status": "pass"}]
        test_results = (5, 2, 0)  # passed, failed, errors
        code_quality_issues = []
        critical_issues = []
        
        verdict = determine_verdict(
            spec_compliance, test_results, code_quality_issues, critical_issues
        )
        
        assert verdict == Verdict.REJECTED
    
    def test_rejected_with_critical_issues(self):
        """Test REJECTED when critical issues found."""
        from vsc.reviewer_logic import determine_verdict, Verdict, ReviewIssue
        
        spec_compliance = [{"status": "pass"}]
        test_results = (5, 0, 0)
        code_quality_issues = []
        critical_issues = [ReviewIssue(
            severity="critical",
            category="security",
            title="SQL Injection vulnerability",
            description="User input not sanitized",
        )]
        
        verdict = determine_verdict(
            spec_compliance, test_results, code_quality_issues, critical_issues
        )
        
        assert verdict == Verdict.REJECTED
    
    def test_rejected_with_failed_requirements(self):
        """Test REJECTED when spec requirements not met."""
        from vsc.reviewer_logic import determine_verdict, Verdict
        
        spec_compliance = [
            {"status": "pass"},
            {"status": "fail"},  # Failed requirement
        ]
        test_results = (5, 0, 0)
        code_quality_issues = []
        critical_issues = []
        
        verdict = determine_verdict(
            spec_compliance, test_results, code_quality_issues, critical_issues
        )
        
        assert verdict == Verdict.REJECTED
    
    def test_changes_requested_with_major_issues(self):
        """Test CHANGES_REQUESTED when many major issues."""
        from vsc.reviewer_logic import determine_verdict, Verdict, ReviewIssue
        
        spec_compliance = [{"status": "pass"}]
        test_results = (5, 0, 0)
        code_quality_issues = [
            ReviewIssue(severity="major", category="code_quality", title=f"Issue {i}", description="")
            for i in range(5)
        ]
        critical_issues = []
        
        verdict = determine_verdict(
            spec_compliance, test_results, code_quality_issues, critical_issues
        )
        
        assert verdict == Verdict.CHANGES_REQUESTED


# =============================================================================
# Verdict Parsing Tests
# =============================================================================

class TestVerdictParsing:
    """Tests for parsing verdicts from messages."""
    
    def test_parse_approved(self):
        """Test parsing APPROVED verdict."""
        from vsc.reviewer_logic import parse_verdict_from_message, Verdict
        
        messages = [
            "APPROVED: The implementation meets all criteria.",
            "APPROVED",
            "APPROVED: Code looks good.",
        ]
        
        for msg in messages:
            verdict, feedback = parse_verdict_from_message(msg)
            assert verdict == Verdict.APPROVED, f"Failed to parse: {msg}"
    
    def test_parse_changes_requested(self):
        """Test parsing CHANGES_REQUESTED verdict."""
        from vsc.reviewer_logic import parse_verdict_from_message, Verdict
        
        msg = "CHANGES_REQUESTED: Need to fix the error handling."
        verdict, feedback = parse_verdict_from_message(msg)
        
        assert verdict == Verdict.CHANGES_REQUESTED
        assert "error handling" in feedback.lower()
    
    def test_parse_rejected(self):
        """Test parsing REJECTED verdict."""
        from vsc.reviewer_logic import parse_verdict_from_message, Verdict
        
        msg = "REJECTED: Security vulnerability found."
        verdict, feedback = parse_verdict_from_message(msg)
        
        assert verdict == Verdict.REJECTED
        assert "security" in feedback.lower()
    
    def test_parse_pending(self):
        """Test parsing unrecognizable verdict returns PENDING."""
        from vsc.reviewer_logic import parse_verdict_from_message, Verdict
        
        msg = "Looks good to me!"
        verdict, feedback = parse_verdict_from_message(msg)
        
        assert verdict == Verdict.PENDING


# =============================================================================
# Test Output Parsing Tests
# =============================================================================

class TestTestOutputParsing:
    """Tests for parsing pytest output."""
    
    def test_parse_passed(self):
        """Test parsing passed tests."""
        from vsc.reviewer_logic import parse_test_output_for_counts
        
        output = "tests/test_example.py::test_one PASSED\ntests/test_example.py::test_two PASSED\n\n2 passed in 0.5s"
        passed, failed, errors = parse_test_output_for_counts(output)
        
        assert passed == 2
        assert failed == 0
        assert errors == 0
    
    def test_parse_failed(self):
        """Test parsing failed tests."""
        from vsc.reviewer_logic import parse_test_output_for_counts
        
        output = "tests/test_example.py::test_one FAILED\n1 failed, 2 passed in 0.5s"
        passed, failed, errors = parse_test_output_for_counts(output)
        
        assert passed == 2
        assert failed == 1
    
    def test_parse_errors(self):
        """Test parsing errors."""
        from vsc.reviewer_logic import parse_test_output_for_counts
        
        output = "ERROR at setup\n1 error in 0.1s"
        passed, failed, errors = parse_test_output_for_counts(output)
        
        assert errors == 1


# =============================================================================
# Review Report Generation Tests
# =============================================================================

class TestReviewReportGeneration:
    """Tests for review report generation."""
    
    def test_generate_report_path(self):
        """Test review report path generation."""
        from vsc.reviewer_logic import generate_review_report_path
        from vsc_config import REVIEWS_DIR
        
        path = generate_review_report_path("my-feature")
        
        assert path.parent == REVIEWS_DIR
        assert path.name.startswith("review-my-feature-")
        assert path.suffix == ".md"
    
    def test_generate_report_content(self):
        """Test review report content generation."""
        from vsc.reviewer_logic import (
            generate_review_report_content,
            ReviewReport,
            Verdict,
        )
        
        report = ReviewReport(
            feature="test-feature",
            verdict=Verdict.APPROVED,
            summary="All tests pass.",
            branch="main",
            commit="abc123",
        )
        
        content = generate_review_report_content(report)
        
        assert "# Code Review Report" in content
        assert "test-feature" in content
        assert "APPROVED" in content
        assert "All tests pass" in content
    
    def test_generate_handoff_content(self):
        """Test review handoff content generation."""
        from vsc.reviewer_logic import (
            generate_review_handoff_content,
            ReviewReport,
            Verdict,
        )
        
        report = ReviewReport(
            feature="test-feature",
            verdict=Verdict.CHANGES_REQUESTED,
            summary="Need changes.",
            branch="main",
            commit="abc123",
        )
        
        content = generate_review_handoff_content(report)
        
        assert "# Review Handoff" in content
        assert "CHANGES_REQUESTED" in content
        assert "test-feature" in content


# =============================================================================
# Spec Compliance Tests
# =============================================================================

class TestSpecCompliance:
    """Tests for spec compliance checking."""
    
    def test_check_compliance_with_implementation(self, tmp_path):
        """Test checking spec compliance against implementation."""
        from vsc.reviewer_logic import check_spec_compliance
        from vsc_config import WORKSPACE_DIR
        import shutil
        
        # Create a temporary workspace
        test_dir = tmp_path / "test_check"
        test_dir.mkdir()
        
        # Create a spec file
        spec_file = test_dir / "SPEC.md"
        spec_file.write_text("""
# Test Spec

## Requirements
- [ ] Feature A should be implemented
- [ ] Feature B should work
- [ ] Error handling should be present
        """)
        
        # Create an implementation file
        impl_file = test_dir / "impl.py"
        impl_file.write_text("""
def feature_a():
    pass

def feature_b():
    pass

try:
    pass
except:
    pass
        """)
        
        # Check compliance
        results = check_spec_compliance(
            spec_file.read_text(),
            [str(impl_file)],
        )
        
        assert len(results) > 0


# =============================================================================
# Code Quality Assessment Tests
# =============================================================================

class TestCodeQualityAssessment:
    """Tests for code quality assessment."""
    
    def test_assess_python_quality(self, tmp_path):
        """Test assessing Python code quality."""
        from vsc.reviewer_logic import assess_code_quality
        
        # Create test files
        test_dir = tmp_path / "quality_test"
        test_dir.mkdir()
        
        good_file = test_dir / "good.py"
        good_file.write_text('''
def calculate_total(amount: int, tax: float) -> float:
    """
    Calculate total with tax.
    
    Args:
        amount: The base amount.
        tax: The tax rate.
        
    Returns:
        Total amount including tax.
    """
    try:
        return amount * (1 + tax)
    except (ValueError, TypeError):
        return 0.0
        ''')
        
        results = assess_code_quality([str(good_file)])
        
        assert len(results) == 3  # type hints, docs, error handling
        
        # Find type hints result
        type_hints_result = next(r for r in results if "Type" in r["aspect"])
        assert type_hints_result["status"] == "pass"


# =============================================================================
# Run Tests
# =============================================================================

if __name__ == "__main__":
    exit_code = pytest.main([__file__, "-v", "--tb=short"])
    sys.exit(exit_code)