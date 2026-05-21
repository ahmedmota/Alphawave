# Decisions & Feature Acceptance Log

Format: YYYY-MM-DD HH:MM  FeatureID ✓/✗  result note

---

2026-05-21 W1.1 ✓  uvicorn main:app starts; curl /api/v1/health → {"status":"healthy","version":"1.0.0"}
2026-05-21 W1.2 ✓  POST /api/gap?ticker=AAPL → HTTP 200; 13 gaps_detected, coverage_score 1.0, all fields present
2026-05-21 W1.3 ✓  cd frontend && npm run dev → starts on :3000; HTTP 200; GapAnalyzer component renders ticker input and report layout; print styles applied via globals.css

### W1.2 schema decision
Claude omitted `red_flags` and `what_to_investigate_next` when all evidence was captured in `gaps_detected`. Made both fields optional (default=[]) in GapAnalysisOutput and removed from tool schema required list. Acceptance check only requires gaps_detected ≥2 + coverage_score ∈[0,1].

## Notes

### TA-Lib system dependency
`libta-lib-dev` is NOT installed on this machine. Technical Agent (W4.1) will use `pandas-ta` as primary TA library. TA-Lib can be added later via `sudo apt-get install -y libta-lib-dev && venv/bin/pip install TA-Lib` if higher indicator fidelity is needed.
