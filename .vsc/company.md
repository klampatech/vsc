# Virtual Software Company - Coding Conventions

## General Principles

1. **No direct filesystem/shell access** - All file operations MUST go through the tool layer
2. **Typed tools** - Use `@tool` decorators with Pydantic validation
3. **Structured output** - All agent outputs should be JSON or markdown
4. **Checkpoint at each phase** - Save state before handoffs

## Agent Responsibilities

### Architect
- Write SPEC.md for every feature
- Include: Overview, Functionality Specification, Acceptance Criteria
- Sign-off document before handoff to Coder

### Coder
- Implement only what is in SPEC.md
- Write tests alongside implementation
- No code should exist without corresponding tests

### Reviewer
- Verify implementation matches SPEC.md
- Check code quality (readability, maintainability)
- Issue verdicts: APPROVED, CHANGES_REQUESTED, REJECTED

### Tester
- Write integration tests
- Execute tests and verify all pass
- Report any discrepancies

## Code Style

- Python: Follow PEP 8, type hints required
- Go: Follow effective Go guidelines
- All languages: formatted with standard tools (gofmt, black, etc.)

## Error Handling

- Always check errors
- Wrap with context using fmt.Errorf (Go) or f"{err}: ..." (Python)
- Never panic, always return errors

## Git Workflow

- Branch per feature: `feature/<feature-name>`
- Commit messages: imperative mood, 72 chars max
- Never commit directly to main
