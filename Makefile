.PHONY: all_maint ftorg_epic

all_maint:
	python3 src/main.py --jql "project = MAINT AND status != Done ORDER BY created DESC"

ftorg_epic:
	python3 src/main.py --jql "'Epic Link' = FTORG-1121"

ftorg_stask:
	python3 src/main.py --jql "issuekey = FTORG-1122"

bugs:
	python3 src/main.py --jql "issuekey = BUGS-2272"