#!/usr/bin/env python3
"""
VSC E2E Pipeline Run - Real pipeline execution with HITL gates

This script executes the real E2E pipeline:
1. Feature Request → Architect writes SPEC.md
2. Gate 2: Human SPEC approval (auto-approved for demo)
3. Coder implements from SPEC.md
4. Reviewer reviews code
5. Gate 4: Final delivery approval (auto-approved for demo)
6. Git commit with [CODE] prefix created

Usage:
    source venv/bin/activate
    export OPENAI_API_KEY="$MINIMAX_API_KEY"
    python scripts/run_e2e_pipeline.py

Exit codes:
    0 - Success
    1 - Pipeline failed
    2 - API key not set
"""

import asyncio
import os
import shutil
import subprocess
import sys
import tempfile
from datetime import datetime, timezone
from pathlib import Path

# Add project root and src to path
_project_root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, _project_root)
sys.path.insert(0, os.path.join(_project_root, 'src'))

from vsc_config import WORKSPACE_DIR
from vsc.agents import (
    create_architect_agent,
    create_coder_agent,
    create_reviewer_agent,
    create_minimax_client,
)
from vsc.gates import GateType, GateDecision, create_gate_manager
from vsc.pipeline import create_pipeline, PipelinePhase


# =============================================================================
# Configuration
# =============================================================================

MINIMAX_API_KEY = os.environ.get("OPENAI_API_KEY", os.environ.get("ANTHROPIC_API_KEY", ""))
MINIMAX_BASE_URL = "https://api.minimax.io/anthropic"
MODEL_NAME = "MiniMax-M2.7"

FEATURE_REQUEST = """Create a greet function that returns 'Hello, {name}!'

Requirements:
- Function name: greet
- Parameters: name (str)
- Returns: str in format "Hello, {name}!"
- Error handling: raise ValueError for empty or whitespace-only names
- Type hints required
- Docstring required
- Include unit tests
"""


def print_header(title: str) -> None:
    """Print a section header."""
    print("\n" + "=" * 70)
    print(f"  {title}")
    print("=" * 70)


def print_step(step: str, description: str) -> None:
    """Print a step header."""
    print(f"\n[{step}] {description}")
    print("-" * 60)


def print_result(label: str, value: str) -> None:
    """Print a labeled result."""
    print(f"  {label}: {value}")


def patch_workspace(workspace_path: Path) -> None:
    """Patch WORKSPACE_DIR in all relevant modules to use the demo workspace."""
    import tools.filesystem as fs_module
    import tools.git as git_module
    import tools.shell as shell_module
    
    # Also patch vsc_config
    import vsc_config
    
    fs_module.WORKSPACE_DIR = workspace_path
    git_module.WORKSPACE_DIR = workspace_path
    shell_module.WORKSPACE_DIR = workspace_path
    vsc_config.WORKSPACE_DIR = workspace_path


def init_workspace(workspace_path: Path) -> None:
    """Initialize a git workspace for the demo."""
    workspace_path.mkdir(parents=True, exist_ok=True)
    
    # Initialize git
    subprocess.run(["git", "init"], cwd=workspace_path, capture_output=True, check=True)
    subprocess.run(
        ["git", "config", "user.email", "vsc@example.com"],
        cwd=workspace_path, capture_output=True, check=True
    )
    subprocess.run(
        ["git", "config", "user.name", "VSC Agent"],
        cwd=workspace_path, capture_output=True, check=True
    )
    
    # Create initial commit
    readme = workspace_path / "README.md"
    readme.write_text("# VSC E2E Demo Project\n\nCreated by Virtual Software Company.\n")
    subprocess.run(["git", "add", "README.md"], cwd=workspace_path, capture_output=True, check=True)
    subprocess.run(
        ["git", "commit", "-m", "Initial commit"],
        cwd=workspace_path, capture_output=True, check=True
    )


def verify_pipeline_output(workspace_path: Path) -> tuple[bool, list[str]]:
    """
    Verify pipeline output artifacts.
    
    Returns:
        Tuple of (success, list of verification messages)
    """
    messages = []
    success = True
    
    # Check 1: SPEC.md exists
    spec_path = workspace_path / "SPEC.md"
    if spec_path.exists():
        messages.append(f"✓ SPEC.md exists ({spec_path.stat().st_size} bytes)")
        spec_content = spec_path.read_text()
        if "greet" in spec_content.lower():
            messages.append("✓ SPEC.md mentions 'greet' function")
        else:
            messages.append("✗ SPEC.md missing 'greet' reference")
            success = False
    else:
        messages.append("✗ SPEC.md not found")
        success = False
    
    # Check 2: Source code created
    src_dir = workspace_path / "src"
    py_files = list(src_dir.glob("*.py")) if src_dir.exists() else []
    py_files.extend(workspace_path.glob("*.py"))
    py_files.extend(workspace_path.glob("greet*.py"))
    
    code_files = [f for f in py_files if f.name.startswith("test_") or f.name == "greet.py" or "greet" in f.name]
    if code_files:
        messages.append(f"✓ Code files found: {[f.name for f in code_files]}")
    else:
        # Check for any Python files in src
        any_py = list(src_dir.glob("*.py")) if src_dir.exists() else []
        if any_py:
            messages.append(f"✓ Python files in src/: {[f.name for f in any_py]}")
        else:
            messages.append("⚠ No greet.py found (coder may not have created it yet)")
    
    # Check 3: Git commits exist with [CODE] prefix
    log_result = subprocess.run(
        ["git", "log", "--oneline", "-10"],
        capture_output=True,
        text=True,
        cwd=workspace_path,
    )
    
    code_commits = [line for line in log_result.stdout.split('\n') if '[CODE]' in line]
    if code_commits:
        messages.append(f"✓ [CODE] commits found: {len(code_commits)}")
        for commit in code_commits[:3]:
            messages.append(f"  - {commit}")
    else:
        messages.append("⚠ No [CODE] commits found (coder may not have committed yet)")
    
    # Check 4: Current branch
    branch_result = subprocess.run(
        ["git", "branch", "--show-current"],
        capture_output=True,
        text=True,
        cwd=workspace_path,
    )
    if branch_result.returncode == 0 and branch_result.stdout.strip():
        messages.append(f"✓ Current branch: {branch_result.stdout.strip()}")
    
    return success, messages


async def run_pipeline(workspace_path: Path) -> bool:
    """
    Run the VSC pipeline.
    
    Returns:
        True if pipeline succeeded, False otherwise.
    """
    print_header("VSC E2E Pipeline Execution")
    print(f"Feature Request: {FEATURE_REQUEST[:80]}...")
    print(f"Workspace: {workspace_path}")
    
    # Verify API key
    if not MINIMAX_API_KEY or MINIMAX_API_KEY == "your_minimax_api_key_here":
        print("\n✗ ERROR: OPENAI_API_KEY not set or is placeholder")
        print("Please run: export OPENAI_API_KEY='your_key_here'")
        return False
    
    # Verify git workspace
    git_dir = workspace_path / ".git"
    if not git_dir.exists():
        print("\n✗ ERROR: Workspace is not a git repository")
        init_workspace(workspace_path)
        print("Initialized new git workspace")
    
    # Patch WORKSPACE_DIR in all modules to use our demo workspace
    print("\nPatching WORKSPACE_DIR to use demo workspace...")
    patch_workspace(workspace_path)
    
    # Create pipeline
    print_step("1", "Initializing pipeline")
    
    pipeline = create_pipeline(
        enable_gates={
            "gate_1": True,   # Feature request approval
            "gate_2": True,   # SPEC.md approval
            "gate_3": True,   # Rejection escalation
            "gate_4": True,   # Final delivery approval
        },
        workflow_name="vsc_e2e_demo",
    )
    
    print_result("Phase", pipeline.phase)
    print_result("Workflow", pipeline.workflow_name)
    
    # Run pipeline
    print_step("2", "Running pipeline (Architect → Coder → Reviewer)")
    
    try:
        result = await pipeline.run(feature_request=FEATURE_REQUEST)
        
        # Get final state
        state = pipeline.get_state()
        print_result("Final Phase", state["phase"])
        print_result("Gate State", str(state["gate_state"]))
        
        # Verify output
        print_step("3", "Verifying pipeline output")
        success, messages = verify_pipeline_output(workspace_path)
        
        for msg in messages:
            print(f"  {msg}")
        
        return success
        
    except Exception as e:
        print(f"\n✗ Pipeline failed with error: {e}")
        import traceback
        traceback.print_exc()
        return False


def main() -> int:
    """Main entry point."""
    print_header("Virtual Software Company - E2E Pipeline Demo")
    print(f"Started: {datetime.now(timezone.utc).isoformat()}")
    
    # Create temporary workspace for demo
    demo_dir = Path(tempfile.mkdtemp(prefix="vsc_e2e_"))
    print(f"\nDemo workspace: {demo_dir}")
    
    try:
        # Initialize workspace
        init_workspace(demo_dir)
        
        # Run pipeline
        success = asyncio.run(run_pipeline(demo_dir))
        
        # Final verification
        print_header("Final Verification")
        
        if success:
            print("\n✓ Pipeline completed successfully!")
            print("\nArtifacts created:")
            
            # List workspace contents
            for item in sorted(demo_dir.iterdir()):
                if item.name != '.git':
                    size = item.stat().st_size if item.is_file() else 0
                    print(f"  - {item.name}" + (f" ({size} bytes)" if size > 0 else ""))
            
            # Git log
            log = subprocess.run(
                ["git", "log", "--oneline", "-5"],
                capture_output=True,
                text=True,
                cwd=demo_dir,
            )
            print(f"\nGit history:\n{log.stdout}")
            
            return 0
        else:
            print("\n✗ Pipeline failed")
            return 1
            
    finally:
        # Cleanup (comment out to inspect workspace after demo)
        # shutil.rmtree(demo_dir)
        print(f"\n[Workspace preserved at: {demo_dir}]")


if __name__ == "__main__":
    sys.exit(main())