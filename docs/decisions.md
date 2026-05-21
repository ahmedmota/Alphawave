# Decisions & Feature Acceptance Log

Format: YYYY-MM-DD HH:MM  FeatureID ✓/✗  result note

---

2026-05-21 W1.1 ✓  uvicorn main:app starts; curl /api/v1/health → {"status":"healthy","version":"1.0.0"}
2026-05-21 W1.2 ✓  POST /api/gap?ticker=AAPL → HTTP 200; 13 gaps_detected, coverage_score 1.0, all fields present
2026-05-21 W1.3 ✓  npm run dev → starts; GET / HTTP 200; page has "AI Quant" text; GET /api/v1/health via proxy → {"status":"healthy"}; rewrite proxy to 127.0.0.1:8000 works

### W1.2 schema decision
Claude omitted `red_flags` and `what_to_investigate_next` when all evidence was captured in `gaps_detected`. Made both fields optional (default=[]) in GapAnalysisOutput and removed from tool schema required list. Acceptance check only requires gaps_detected ≥2 + coverage_score ∈[0,1].

### W1.3 bug fix — sync Anthropic client blocked uvicorn event loop
Root cause of "page not showing in browser": `anthropic.Anthropic` (sync) used inside `async def` FastAPI route
blocked the entire uvicorn event loop for the ~60s API call duration. During that window uvicorn could not
serve ANY request including GET /. Fixed: switched to `AsyncAnthropic` with `await` in `src/api/routes/gap.py`.
Also hardened Next.js rewrite proxy default from `localhost` to `127.0.0.1` to avoid IPv6/IPv4 ambiguity on WSL.

## Notes

### TA-Lib system dependency
`libta-lib-dev` is NOT installed on this machine. Technical Agent (W4.1) will use `pandas-ta` as primary TA library. TA-Lib can be added later via `sudo apt-get install -y libta-lib-dev && venv/bin/pip install TA-Lib` if higher indicator fidelity is needed.
