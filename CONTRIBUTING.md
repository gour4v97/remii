# Contributing

## Setup
```powershell
py -m pip install -r python/requirements.txt
```

## Running Tests
From the repository root:
```powershell
$env:PYTHONPATH = "python"
$env:REMII_NO_UPDATE_CHECK = "1"
py -m unittest discover -s python/tests -v
```

## Pull Requests
- Keep changes focused and minimal.
- Add or update unit tests in `python/tests/` for any non-trivial logic.
- Open PRs against a feature branch, not directly to `main`.
