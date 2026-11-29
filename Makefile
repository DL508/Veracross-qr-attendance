.PHONY: install test validate demo badges clean

install:
	cd middleware && pip install -r requirements.txt
	cd qr-generator && pip install -r requirements.txt

validate:
	cd middleware && PYTHONPATH=.:tests python tests/e2e_validate.py
	cd middleware && PYTHONPATH=.:tests python tests/realtime_validate.py

test: validate

demo:
	cd middleware && uvicorn main:app --reload --port 8000

badges:
	cd qr-generator && python generate_qr_codes.py --csv students.example.csv --school "Demo School" --out out

clean:
	find . -name __pycache__ -type d -exec rm -rf {} + 2>/dev/null || true
	rm -f middleware/*.sqlite3* /tmp/*_scans.sqlite3*
