.PHONY: all_maint ftorg_epic ftorg_stast bugs lint format

all_maint:
	python3 -m src.main --jql "project = MAINT AND status != Done ORDER BY created DESC" --limit 120

ftorg_epic:
	python3 -m src.main --jql "'Epic Link' = FTORG-318" --limit 50 --output-type "console"

ftorg_stask:
	python3 -m src.main --jql "issuekey = FTORG-1122" --limit 120

bugs:
	python3 -m src.main --jql "issuekey = BUGS-2272" --limit 120

SRC = src

lint:
	black --check $(SRC)
	isort --check-only $(SRC)
	flake8 $(SRC)
	mypy $(SRC)
	ruff check $(SRC)

format:
	black $(SRC)
	isort $(SRC)
	ruff check $(SRC) --fix
