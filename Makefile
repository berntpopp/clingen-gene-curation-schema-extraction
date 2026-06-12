.DEFAULT_GOAL := help
PKG := clingen_sop_extract
UV := uv

.PHONY: help
help: ## Show this help
	@grep -hE '^[a-zA-Z_-]+:.*?## .*$$' $(MAKEFILE_LIST) | \
		awk 'BEGIN {FS = ":.*?## "}; {printf "  \033[36m%-22s\033[0m %s\n", $$1, $$2}'

# ---- Setup -----------------------------------------------------------------
.PHONY: install sync lock upgrade
install: ## Install project + dev deps + all extras (uv)
	$(UV) sync --all-extras --group dev
sync: install ## Alias for install
lock: ## Resolve and update uv.lock
	$(UV) lock
upgrade: ## Upgrade locked dependencies
	$(UV) lock --upgrade

# ---- Quality ---------------------------------------------------------------
.PHONY: format format-check lint lint-fix lint-loc typecheck
format: ## Format code with Ruff
	$(UV) run ruff format $(PKG) scripts tests
format-check: ## Check formatting without writing
	$(UV) run ruff format --check $(PKG) scripts tests
lint: ## Lint with Ruff
	$(UV) run ruff check $(PKG) scripts tests
lint-fix: ## Lint and apply safe fixes
	$(UV) run ruff check --fix $(PKG) scripts tests
lint-loc: ## Enforce per-file line budget (default 600)
	$(UV) run python scripts/check_file_size.py
typecheck: ## Type-check with mypy
	$(UV) run mypy $(PKG)

# ---- Tests -----------------------------------------------------------------
.PHONY: test test-unit test-integration test-cov
test: ## Run tests (serial, skip integration)
	$(UV) run pytest -m "not integration"
test-unit: ## Run unit tests only
	$(UV) run pytest tests/unit -m "not integration"
test-integration: ## Run integration tests (network/LLM)
	$(UV) run pytest -m integration
test-cov: ## Run tests with coverage (HTML + terminal)
	$(UV) run pytest -m "not integration" --cov=$(PKG) --cov-report=term-missing --cov-report=html

# ---- Composite -------------------------------------------------------------
.PHONY: check ci-local precommit
check: format lint ## Format + lint
ci-local: format-check lint lint-loc typecheck test ## Full local CI gate
precommit: ci-local ## Alias for ci-local

# ---- Pipeline (convenience wrappers around the CLI) ------------------------
.PHONY: pipeline parse chunk extract build-kb scrape mcp-serve schemas
pipeline: ## Run full SOP pipeline for VERSION (default v12)
	$(UV) run clingen-sop pipeline --version $(or $(VERSION),v12)
parse: ## Parse SOP PDF -> document/markdown/tables/figures
	$(UV) run clingen-sop parse --version $(or $(VERSION),v12)
describe: ## Vision-describe figures (alt-text for RAG; needs ANTHROPIC_API_KEY)
	$(UV) run clingen-sop describe --version $(or $(VERSION),v12)
chunk: ## Chunk a parsed SOP into RAG units
	$(UV) run clingen-sop chunk --version $(or $(VERSION),v12)
extract: ## LLM rule extraction -> rules JSON
	$(UV) run clingen-sop extract --version $(or $(VERSION),v12)
build-kb: ## Build the SQLite RAG knowledge base
	$(UV) run clingen-sop build-kb --version $(or $(VERSION),v12)
scrape: ## Scrape example ClinGen curations (set SOP=SOPxx; PLAYWRIGHT=1 for structured tables)
	$(UV) run clingen-sop scrape $(if $(SOP),--sop $(SOP),) --limit $(or $(LIMIT),25) $(if $(PLAYWRIGHT),--playwright,)
schemas: ## Export JSON Schema artifacts to schemas/
	$(UV) run clingen-sop export-schemas
mcp-serve: ## Start the MCP server over the knowledge base (stdio)
	$(UV) run clingen-sop-mcp

# ---- Cleanup ---------------------------------------------------------------
.PHONY: clean
clean: ## Remove caches and generated reports
	rm -rf .pytest_cache .ruff_cache .mypy_cache htmlcov .coverage
	find . -type d -name __pycache__ -prune -exec rm -rf {} +
