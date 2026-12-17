.PHONY: lint test docs

lint:
	uv run pre-commit run --all-files

test:
	cargo test --lib --locked
	cargo test --manifest-path src/domain/Cargo.toml --locked
	cargo test --manifest-path src/application/Cargo.toml --locked
	cargo test --manifest-path src/adapters/Cargo.toml --locked
	uv run pytest

docs:
	uv run --no-sync python scripts/check_api_docstrings.py
	uv run --no-sync python scripts/run_docs_examples.py
	NO_MKDOCS_2_WARNING=1 uv run --no-sync mkdocs build --strict
