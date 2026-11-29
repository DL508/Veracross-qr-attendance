# Contributing

Thanks for your interest in improving this project! Every contribution helps,
whether it's a typo fix, a bug report, or a new feature.

> **Non-technical school staff:** you don't need this developer guide — see
> ["Found a problem?"](README.md#found-a-problem-for-school-staff)
> in the README for a two-minute, plain-English way to report an issue.

## Ground rules

- **Never commit real credentials.** `.env` is gitignored; only `.env.example`
  (with placeholders) belongs in the repo. The same goes for any Veracross
  client secret, signing secret, device key, or student data.
- **Keep the validation green.** Any change to `middleware/` must pass both test
  suites before a PR is merged (CI runs them automatically).
- **No student PII in issues or test fixtures.** Use the synthetic roster in
  `qr-generator/students.example.csv`.

## Getting set up

```bash
cd middleware
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
PYTHONPATH=.:tests python tests/e2e_validate.py        # 41 checks
PYTHONPATH=.:tests python tests/realtime_validate.py   # 14 checks
```

## Workflow

1. Fork the repository
2. Create a feature branch: `git checkout -b feature/amazing-feature`
3. Make your change and add/adjust tests
4. Run both suites locally (and `python -m py_compile` on changed modules)
5. Commit using Conventional Commits: `git commit -m 'feat: add amazing feature'`
6. Push and open a Pull Request describing the change and how you tested it

## Good first issues

- Additional attendance status mappings (e.g. "Excused", "Field Trip")
- A reconcile cron example (systemd timer / GitHub Action)
- Localization of the kiosk UI strings
- An Android/Chromebook kiosk client that speaks the same `/api/scan` contract
