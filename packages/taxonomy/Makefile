.PHONY: convert validate normalize classify report dashboard explorer validation all install
.PHONY: comparison comparison-check test

comparison:
	python -m src.criteria_workbench init
	python -m src.criteria_workbench build --projection umap

comparison-check:
	python -m src.criteria_workbench validate

test:
	python -m unittest discover -s tests -v

install:
	pip install -e .

convert:
	python -m src.taxonomy_converter

validate:
	python -m src.taxonomy_validator

normalize:
	python -m src.test_normalizer

classify:
	python -m src.classifier_runner

report:
ifdef RUN_ID
	python -m src.report_generator --run-id $(RUN_ID)
else
	python -m src.report_generator --run-id $$(ls -1t runs/ | head -1)
endif

dashboard:
	python -m src.build_dashboard

explorer:
ifdef SOURCE
	python -m src.build_taxonomy_explorer --source "$(SOURCE)"
else
	python -m src.build_taxonomy_explorer
endif

validation:
	python -m src.build_validation_app

all: convert validate normalize

.PHONY: semantic-map
semantic-map:
	python -m src.criteria_workbench init
	python -m src.criteria_workbench semantic
