# Library Management System — IT3120E Group 9 (complete project)

| Folder | What is inside |
|---|---|
| `app/` | The working web application (Python/Flask): source code, tests, SQL, diagrams, screenshots, test results. **Start with `app/README.md`.** |
| `report/LMS_Full_Report.pdf` | Report version 1 (analysis and design, Chapters 1–7, Appendix A/B) |
| `report/LMS_Report_Update_Ch5-6.docx` (+ .pdf) | Version 2 of Chapters 5 and 6: implementation, deployment, test results, Appendix B status, screenshots |

Quick start:

```bash
cd app
pip install -r requirements.txt
python -m flask --app lms run        # http://localhost:5000  (librarian@lms.local / Librarian@123)
python -m pytest -q tests            # 211 passed
```

Diagrams: `app/docs/diagrams/png` (sources in `src/`, Mermaid + Graphviz).
SQL: `app/sql/postgresql/01_schema.sql`, `02_implementation_additions.sql`, `03_sample_data.sql`.
Per-test results: `app/docs/test-results/lms_test_cases.csv`.
