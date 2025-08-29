.PHONY: lint format

SRC = src

lint:
	ruff check $(SRC)
	mypy --config-file pyproject.toml $(SRC)
	black --check $(SRC)

format:
	ruff check $(SRC) --fix
	black $(SRC)
