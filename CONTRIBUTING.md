# Contributing to Photo Organizer

Thank you for your interest in contributing to Photo Organizer! This document provides guidelines and information for contributors.

## Code of Conduct

This project prioritizes **data safety above all else**. Any contribution must maintain or improve the safety guarantees of the photo organizer.

## Development Environment

### Prerequisites

- Python 3.11 or 3.12
- [uv](https://docs.astral.sh/uv/) (recommended) or pip
- Git

### Setup

1. **Fork and clone the repository**
   ```bash
   git clone https://github.com/YOUR_USERNAME/photo-organizer.git
   cd photo-organizer
   ```

2. **Set up development environment**
   ```bash
   make dev
   # or manually: uv sync --dev
   ```

3. **Verify setup**
   ```bash
   make test
   # Should show: 84+ tests passing
   ```

## Development Workflow

### Before Making Changes

1. **Create a feature branch**
   ```bash
   git checkout -b feature/your-feature-name
   ```

2. **Understand the codebase**
   - Read the existing code and tests
   - Understand safety-critical operations
   - Review existing patterns and conventions

### While Developing

1. **Write tests first** (TDD encouraged)
   ```bash
   # Add tests for new functionality
   # Run tests frequently
   make test
   ```

2. **Follow code style**
   ```bash
   # Format code
   make format
   
   # Check linting
   make lint
   ```

3. **Maintain type safety**
   ```bash
   # Check types (encouraged but not required to pass)
   uv run mypy photo_organizer/
   ```

### Before Submitting

1. **Run full test suite**
   ```bash
   make test
   ```

2. **Check code quality**
   ```bash
   make lint
   make format
   ```

3. **Test manually if applicable**
   - Use test photos (never use personal photos in tests)
   - Test in dry-run mode first
   - Verify no data loss scenarios

## Code Standards

### Safety Requirements

1. **Never lose data**
   - Files must be copied before being deleted
   - Checksums must verify integrity
   - Failed operations must be rolled back

2. **Never overwrite existing files**
   - Always check for existing files
   - Use incremental naming for conflicts

3. **Comprehensive testing**
   - All safety-critical operations must have tests
   - Test both success and failure scenarios
   - Include edge cases and error conditions

### Code Style

1. **Python Style**
   - Use Black for formatting (88 character line length)
   - Follow PEP 8 conventions
   - Use type hints where possible

2. **Documentation**
   - Docstrings for all public functions
   - Clear comments for complex logic
   - Update README for new features

3. **Git Commits**
   - Use descriptive commit messages
   - Reference issues when applicable
   - Keep commits focused and atomic

## Testing Guidelines

### Test Categories

1. **Unit Tests**: Test individual functions
2. **Integration Tests**: Test component interactions
3. **Safety Tests**: Test critical safety scenarios
4. **Edge Case Tests**: Test boundary conditions

### Writing Tests

```python
def test_feature_name():
    """Test that feature works correctly"""
    # Arrange: Set up test data
    config = Config(...)
    
    # Act: Perform the operation
    result = organizer.process_file(test_file)
    
    # Assert: Verify the results
    assert result['success'] is True
    assert original_file.exists()  # Safety check
```

### Test File Requirements

- Use `tests/` directory structure
- Name tests descriptively: `test_feature_description`
- Include both positive and negative test cases
- Test safety scenarios (data loss prevention)

## Pull Request Process

### Before Opening a PR

1. **Ensure CI will pass**
   ```bash
   make test    # All tests pass
   make lint    # No linting errors
   make format  # Code is formatted
   ```

2. **Update documentation**
   - Update README if adding features
   - Add docstrings to new functions
   - Update CHANGELOG if significant

3. **Test thoroughly**
   - Test the happy path
   - Test error conditions
   - Test with various file types and scenarios

### PR Requirements

1. **Description**
   - Clear description of changes
   - Reference any related issues
   - Explain the reasoning behind changes

2. **Testing**
   - All existing tests pass
   - New tests for new functionality
   - Manual testing performed (describe results)

3. **Safety Review**
   - No risk of data loss
   - Maintains existing safety guarantees
   - Error handling is robust

### Review Process

1. **Automated Checks**
   - CI must pass (tests, linting, security)
   - Code coverage should be maintained

2. **Manual Review**
   - Code quality and style
   - Safety and security review
   - Documentation completeness

3. **Final Approval**
   - At least one maintainer approval
   - All feedback addressed
   - CI passing

## Release Process

Releases are automated via GitHub Actions when tags are pushed:

1. **Version Bumping**
   - Update version in `pyproject.toml`
   - Update CHANGELOG.md

2. **Tagging**
   ```bash
   git tag v0.2.0
   git push origin v0.2.0
   ```

3. **Automated Release**
   - GitHub Actions builds and tests
   - Creates GitHub release
   - Uploads distribution packages

## Getting Help

- **Issues**: Use GitHub Issues for bugs and feature requests
- **Questions**: Start a Discussion on GitHub
- **Security**: Email security issues privately (see SECURITY.md)

## Types of Contributions

### Code Contributions
- Bug fixes
- New features
- Performance improvements
- Security enhancements

### Non-Code Contributions
- Documentation improvements
- Test case additions
- Issue reporting and triage
- User experience feedback

## Recognizing Contributors

All contributors will be recognized in:
- GitHub contributors list
- Release notes for significant contributions
- Special recognition for safety improvements

Thank you for helping make photo organization safer and more reliable!