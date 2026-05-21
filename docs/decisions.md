# Decisions & Feature Acceptance Log

Format: YYYY-MM-DD HH:MM  FeatureID ✓/✗  result note

---

2026-05-21 W1.1 ✓  uvicorn main:app starts; curl /api/v1/health → {"status":"healthy","version":"1.0.0"}

## Notes

### TA-Lib system dependency
`libta-lib-dev` is NOT installed on this machine. Technical Agent (W4.1) will use `pandas-ta` as primary TA library. TA-Lib can be added later via `sudo apt-get install -y libta-lib-dev && venv/bin/pip install TA-Lib` if higher indicator fidelity is needed.
