.PHONY: lint lint-rust lint-rust-all lint-api test docs

MANIFEST ?= Cargo.toml

lint:
	uv run --no-sync pre-commit run --all-files --hook-stage pre-push --show-diff-on-failure

lint-rust:
	cargo fmt --manifest-path $(MANIFEST) --check
	cargo clippy --manifest-path $(MANIFEST) --locked --all-targets -- -D warnings

lint-rust-all:
	$(MAKE) lint-rust MANIFEST=src/domain/Cargo.toml
	$(MAKE) lint-rust MANIFEST=src/application/Cargo.toml
	$(MAKE) lint-rust MANIFEST=src/adapters/Cargo.toml
	$(MAKE) lint-rust MANIFEST=Cargo.toml

lint-api:
	uv sync --locked --inexact --reinstall-package ruxcel
	cd tests/e2e && uv run --no-sync python -m mypy.stubtest ruxcel --allowlist ../../scripts/stubtest-allowlist.txt
	uv run --no-sync python -m pytest -q tests/e2e/installed/signatures.py tests/e2e/test_installed_typing.py -k 'signature or local_typing'

test:
	cargo test --all-targets --locked
	cargo test --manifest-path src/domain/Cargo.toml --locked --all-targets
	cargo test --manifest-path src/application/Cargo.toml --locked --all-targets
	cargo test --manifest-path src/adapters/Cargo.toml --locked --all-targets
	uv run --no-sync pytest

docs:
	uv run --no-sync python scripts/check_api_docstrings.py
	uv run --no-sync python scripts/run_docs_examples.py
	NO_MKDOCS_2_WARNING=1 uv run --no-sync mkdocs build --strict
	uv run --no-sync python -I scripts/check_docs_site.py

.PHONY: docs-browser test-infra
docs-browser:
	npm install --prefix target/docs-browser --no-fund --no-audit --ignore-scripts --no-save playwright-core@1.56.1
	node scripts/check_docs_browser.cjs

test-infra:
	PYTHONPATH=benchmarks uv run --no-sync python -m pytest -q benchmarks/tests scripts
