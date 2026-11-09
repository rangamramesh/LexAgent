.PHONY: install ingest ask ui api test eval

install:
	pip install -e ".[ui,dev]"

ingest:
	lexagent ingest

ask:
	lexagent ask "$(Q)" --trace

ui:
	streamlit run app/streamlit_app.py

api:
	lexagent serve

test:
	pytest -q

eval:
	python evals/run_eval.py
