# Run `make setup` once, then any target below.
UV_VERSION := $(shell awk '$$1 == "uv" {print $$2; exit}' tools.lock)
UV := .tools/uv-$(UV_VERSION)/uv
# Keep Python and the package cache inside the project too.
export UV_PYTHON_INSTALL_DIR := $(CURDIR)/.tools/python
export UV_PYTHON_PREFERENCE := only-managed
export UV_CACHE_DIR := $(CURDIR)/.tools/uv-cache
RUN := $(UV) run --locked

.PHONY: setup fetch transform validate render all test clean-build

setup:            ## Install pinned tools and dependencies into this folder
	./scripts/bootstrap.sh
	$(UV) sync --locked

fetch:            ## Download new snapshots (only stage using the network): make fetch SOURCE=id
	$(RUN) python -m ctami fetch $(SOURCE)

transform:        ## Raw snapshots -> data/processed/*.csv
	$(RUN) python -m ctami transform

validate:         ## Write build/validation_report.md; fails on hard errors
	$(RUN) python -m ctami validate

render:           ## Processed data -> PDFs in build/pdf: make render TOWN="New Haven"
	$(RUN) python -m ctami render $(if $(TOWN),"$(TOWN)")

# `all` starts from the pinned snapshots, so it deliberately does not fetch.
all:              ## Rebuild everything from pinned snapshots
	$(MAKE) transform
	$(MAKE) validate
	$(MAKE) render

test:             ## Run the test suite (this is the CI command)
	$(RUN) pytest

clean-build:      ## Delete generated output only; never touches data/
	rm -rf build
