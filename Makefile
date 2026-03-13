PYTHON = uv run python3
SRCS_DIR = srcs

export PYTHONPATH := $(SRCS_DIR)

EXTRA_ARGS := $(wordlist 2, $(words $(MAKECMDGOALS)), $(MAKECMDGOALS))
$(eval $(EXTRA_ARGS):;@:)

install:
	uv sync

run:
	$(PYTHON) main.py $(EXTRA_ARGS)

debug:
	$(PYTHON) -m pdb main.py $(EXTRA_ARGS)

lint:
	$(PYTHON) -m flake8 $(SRCS_DIR) main.py
	$(PYTHON) -m mypy $(SRCS_DIR) main.py --warn-return-any --warn-unused-ignores --ignore-missing-imports --disallow-untyped-defs --check-untyped-defs

clean:
	find . -type d -name __pycache__ -exec rm -rf {} +
	find . -type d -name .mypy_cache -exec rm -rf {} +

.PHONY: install run debug lint clean
