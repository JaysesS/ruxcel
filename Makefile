.PHONY: lint test

lint:
	uv run pre-commit run --all-files

test:
	cargo test --lib --locked
	cargo test --manifest-path src/domain/Cargo.toml --locked
	cargo test --manifest-path src/application/Cargo.toml --locked
	cargo test --manifest-path src/adapters/Cargo.toml --locked
	uv run pytest
