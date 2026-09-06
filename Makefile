.PHONY: lint test

lint:
	uv run pre-commit run --all-files

test:
	uv run pytest
