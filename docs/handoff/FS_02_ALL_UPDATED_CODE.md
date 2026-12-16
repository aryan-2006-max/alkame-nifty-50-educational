# FS-02 Updated File Index

All FS-02 implementation files live directly in the repository (this index replaces the static code dump so documentation never drifts out of sync with tested source files):

1. `human_insight_manager.py` — (F05: validated, transactional override recording and signal application)
2. `app.py` — (F05, F40: Streamlit override persistence/flash UX, audit trail, uncalibrated score wording)
3. `predictor.py` — (F36, F40: `classify_position_intent`, signal intent metadata, uncalibrated score wording)
4. `position_planner.py` — (F35, F36: free cash & symbol caps, portfolio risk budget scaling, `user_cost` averaging-down guardrails, SELL intent disambiguation)
5. `narrative_builder.py` — (F35, F40: `PositionPlan` integration, simulation disclaimer, raw score vs calibrated probability formatting)
6. `scalping.py` — (F40: `ranking_score` vs `calibrated_probability` separation)
7. `api.py` — (F36, F40: `/api/scalping` score separation, `humanize_reasoning` leakage guard, position intent fields)
8. `backend/main.py` — (F48: `/symbols` endpoint and Vite CORS configuration)
9. `backend/schemas.py` — (F05, F36, F48: `SymbolsResponse`, `SignalResponse` intent/level fields, strict `OverrideRequest` validators, `OverrideHistoryResponse`)
10. `backend/routers/signals.py` — (F36: populates position intent and price level fields in `SignalResponse`)
11. `backend/routers/overrides.py` — (F05, F48: `POST /override` and `GET /override/{symbol}` audit endpoints)
12. `frontend/src/api.js` — (F48: `fetchSymbols`, `fetchSignal`, `fetchHistory`, `fetchOverrides`, `submitOverride`)
13. `frontend/src/App.jsx` — (F48: dynamic symbol fetching via `api.js`, custom symbol loader)
14. `frontend/src/components/SignalCard.jsx` — (F40, F48, F57: position intent display, calibrated vs raw score UI, override form & audit trail, prediction history, lint-clean async `useEffect`)
15. `frontend/src/App.css` & `frontend/src/index.css` — (F48: clean responsive styling)
16. `frontend/package-lock.json` — (F56: `npm audit fix` clean lockfile with 0 vulnerabilities)
17. `tests/fs_02/` — (26 unit and FastAPI integration tests covering F05, F35, F36, F40, F48, F57)
18. `docs/handoff/FS-02.md` — (Handoff & verification report)
