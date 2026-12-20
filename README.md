# Class Record and Grade Computation Analyzer

Imports class scores from CSV, computes transmuted grades with the instructor's own criteria, and shows students every step of the computation.

**Live URL:** https://class-record-analyzer.onrender.com (the first visit can take about a minute while the free service wakes up)

## 2. Problem, objectives and users

Instructors compute grades in spreadsheets with formulas that break, and students cannot see how their grade was computed.

Objectives:

1. Import scores from CSV and reject mistakes with a clear reason.
2. Let each instructor set their own criteria, weights and transmutation rule.
3. Compute grades the same way every time and show the full computation.
4. Give the instructor class statistics and a grade report.

Users: **instructors**, who manage classes and scores, and **students**, who see only their own grades.

## 3. Features

| Feature | Screenshot |
|---|---|
| Class record with scores, percentages, point grades and INC | ![Class record](docs/screenshots/class-record.png) |
| CSV or Excel import that lists skipped rows and reasons | ![Import](docs/screenshots/import.png) |
| Grading criteria that can be nested, and assessments | ![Setup](docs/screenshots/setup.png) |
| Class statistics, grade distribution and INC count | ![Statistics](docs/screenshots/statistics.png) |
| The student's own step-by-step computation | ![Student grade](docs/screenshots/student-grade.png) |
| The same page on a phone | <img src="docs/screenshots/student-phone.png" alt="Student grade on a phone" width="240"> |
| An INC grade: what is missing and the class standing | ![INC grade](docs/screenshots/inc-grade.png) |
| The printable Report of Grades with the PSU logo | ![Report of grades](docs/screenshots/print-grades.png) |

Instructors can also add, edit and remove students, download a CSV or Excel template, and export the grade report. Students join a class with its class code and can print their report. Every user can change their password by clicking their name.

### Added in the ELEC 4 revision

| Feature | Where |
|---|---|
| **Excel formatter.** *Export to Excel* gives a formatted class record (`.xlsx`): PSU letterhead, every score, the percentage, the grade and the remark, frozen headers, red cells for missing scores, colored Failed and INC rows, and landscape legal-size print settings. The import template is also offered as `.xlsx`, and the import accepts `.xlsx` as well as `.csv` | `services/excel.py`, `pipeline/acquire.py` `excel_to_csv()` |
| **INC grade category.** A student with missing work whose submitted work is passing gets **INC (Incomplete)** instead of a final grade. The same holds while the class still has requirements that were not given yet (for example, no final exam yet): a passing grade so far shows INC, not Passed. If the submitted work is failing too, the grade stays 5.00 Failed. A scores file can type `INC` in a cell to mark a requirement not yet submitted | `models/grading.py` `GradeBook.grade()`, `missing_items()`, `pending_items()` |
| **Print grade format.** *Print grades* opens the Report of Grades: letterhead, class details, the numbered class list with final grades and remarks, the missing items of each INC student, a summary of Passed, Failed and INC, the grading system, and signature lines for the instructor, program chair and dean. The student's *Print report* also carries the letterhead | `templates/print_grades.html`, `templates/_letterhead.html` |
| **Pangasinan State University logo.** Shown on the printed report and inside the Excel class record when `static/img/psu-logo.png` is present | `services/school.py` |

Students create their own account on the sign-up page. The student number may be typed with or without dashes (`23LN0001` is saved as `23-LN-0001`). The sign-in page lists the sample accounts the panel can use. On a phone, the class lists turn into cards so the grade is always visible.

### How a grade is computed

1. For each criterion, scores and highest scores are added up, then transmuted. Base-50 example: `35 / 45 × 50 + 50 = 88.89`.
2. Each result is multiplied by its weight and added, level by level.
3. A missing score counts as 0. An assessment that nobody has taken yet is left out, and the grade is marked as partial.
   If the student has a missing score, the grade is also computed with their missing work left out (the class standing). When the class standing is passing, the remark is **INC** instead of the computed grade. A passing grade is also INC while some assessments have not been given to the class yet. INC grades are counted on their own in the statistics.
4. The percentage is rounded to a whole number (0.5 goes up) and matched to the point scale in `models/scale.py`. Check that table against the registrar's before real use.

## 4. Tech stack

| Part | Used |
|---|---|
| Language | Python 3.11 or newer (developed on 3.14, deployed on 3.13) |
| Framework | Flask 3.1 |
| Database | SQLite, through Python's `sqlite3` |
| Frontend | Jinja templates, CSS and plain JavaScript; no UI library |
| Testing | `unittest` and `unittest.mock` |
| Hosting | Render free plan, with gunicorn |

Modules installed with pip, the same as `requirements.txt`:

| Module | Version | Why |
|---|---|---|
| blinker | 1.9.0 | Needed by Flask |
| certifi | 2026.11.20 | Needed by requests |
| charset-normalizer | 3.5.3 | Needed by requests |
| click | 8.5.1 | Needed by Flask (commands) |
| Flask | 3.1.3 | Web framework |
| gunicorn | 27.0.1 | Production server on Render |
| idna | 3.21 | Needed by requests |
| itsdangerous | 2.2.0 | Needed by Flask (signed cookies) |
| Jinja2 | 3.1.6 | Needed by Flask (templates) |
| MarkupSafe | 3.0.4 | Needed by Jinja2 |
| et_xmlfile | 2.0.0 | Needed by openpyxl |
| openpyxl | 3.1.5 | Reads and writes Excel `.xlsx` files |
| pillow | 13.0.0 | Lets openpyxl put the logo inside the Excel file |
| python-dotenv | 1.2.4 | Loads `.env` |
| requests | 2.34.2 | Calls QuickChart |
| urllib3 | 2.8.0 | Needed by requests |
| Werkzeug | 3.1.9 | Needed by Flask; also hashes passwords |

## 5. System architecture

The full page is at `/architecture` in the system and in [docs/architecture.html](docs/architecture.html).

```mermaid
flowchart TB
    U[Instructor and student browsers] -->|HTTPS, JSON| R[Routes: pages and /api]
    R --> S[Services]
    R --> P[Pipeline]
    P --> M[Models: criteria, transmutation, scale]
    S --> M
    P --> S
    S -->|SQL| D[(SQLite)]
    S -->|HTTPS| Q[QuickChart]
```

## 6. Pipeline

```mermaid
flowchart LR
    U[CSV upload or command line] --> A[1. Acquire]
    A --> V[2. Validate]
    V -->|valid rows| C[3. Clean]
    V -->|bad rows| X[(Rejected rows)]
    V -->|wrong columns| F[Run fails, nothing saved]
    C -->|duplicates| X
    C --> P[4. Process: transmute and compute]
    P --> S[5. Store]
    S --> D[(SQLite)]
    S --> R[6. Serve]
    R --> O[Grade report CSV]
    D --> API[REST API]
    API --> W[Pages and statistics]
    API -->|counts per grade| Q[QuickChart]
```

| Stage | Input | What it does | Output |
|---|---|---|---|
| Acquire | CSV file | Reads the file, including ones saved by Excel | Rows with line numbers |
| Validate | Rows | Checks columns, student numbers, names and score limits | Valid rows; bad rows go to the rejected list |
| Clean | Valid rows | Fixes spacing and capitals, marks blanks as missing, removes duplicates | One row per student |
| Process | Rows and saved scores | Transmutes scores and computes the criteria tree | Grades for the class |
| Store | Rows and grades | Saves everything in one transaction | Database records |
| Serve | Grades | Writes the report file; the API and pages read the results | Report CSV, API, charts |

The `/pipeline` page shows this diagram with the result of the last run. More details: [docs/pipeline.md](docs/pipeline.md).

![Pipeline page](docs/screenshots/pipeline.png)

## 7. Course topics map

| Topic | Where it is used |
|---|---|
| Variables, data types, `+ - * /` | `models/transmutation.py` `_convert()`; `models/grading.py` `compute()` |
| `//`, `%`, `**` | `models/statistics.py` `median()` and `standard_deviation()` |
| Input | `pipeline/run.py` `ask_for_class()`; every web form |
| Strings and string methods | `pipeline/clean.py` `tidy_name()`, `clean_row()`; `pipeline/validate.py` `is_missing()` |
| `if`, `elif`, `else` | `pipeline/validate.py` `parse_score()`; `services/classes.py` `save_criteria()` |
| `for` and `continue` | `pipeline/clean.py` `CleanStage.run()`; `pipeline/acquire.py` `read_csv()` |
| `for` and `break` | `models/scale.py` `to_point()` |
| `while` | `services/classes.py` `new_join_code()`; `pipeline/run.py` `ask_for_class()` |
| Lists | `pipeline/base.py` `ImportContext.rows` |
| Tuples | `models/scale.py` `POINT_SCALE`; `services/classes.py` `STANDARD_LAYOUT` |
| Dictionaries | `models/transmutation.py` `TRANSMUTERS`; `pipeline/process.py` `merge_students()` |
| Functions and modules | One module per pipeline stage; packages `models`, `pipeline`, `services`, `routes` |
| Sets | `pipeline/clean.py` `seen`; `pipeline/validate.py` `check_header()`; `pipeline/process.py` `given_assessments()` |
| Custom exceptions | `models/errors.py`; raised in `pipeline/validate.py` `check_header()`, caught in `pipeline/run.py` `run_stages()` |
| `try / except / else / finally` | `pipeline/run.py` `run_stages()` |
| File input and output | `pipeline/acquire.py` `read_bytes()`; `pipeline/serve.py` `ServeStage.run()` |
| Recursion | `models/grading.py` `CriteriaGroup.compute()` (base case: `AssessmentGroup.compute()`) and `validate_criteria()` |
| Classes, objects, constructors | `models/grading.py` `Student`, `GradeBook` |
| `_protected`, `__private` | `GradeBook._rule`; `Student.__scores`, changed only by `set_score()` |
| Inheritance | `Transmuter` → `BasedTransmuter` → `Base50`; `PipelineStage` → six stages |
| Polymorphism | `run_stages()` calls `run()` on every stage; `ServeStage` overrides `count()`; each `Transmuter` has its own `_convert()` |

## 8. RESTful API

Bodies are JSON. Every error has the form `{"error": "message"}`. Status codes: 200, 201, 204, 400 invalid, 401 not signed in, 403 not allowed, 404 not found, 409 conflict, 413 too large, 429 too many wrong passwords, 500, 503 chart service down. "Owner" is the instructor who teaches the class.

| Method | Path | Description | Request body | Sample response | Role |
|---|---|---|---|---|---|
| GET | `/api/health` | Is the server working | – | `{"status":"ok"}` | Anyone |
| POST | `/api/users` | Create an account | `{"role":"student","username":"isay","password":"…","first_name":"Isay","last_name":"Ramos","student_no":"23-LN-0100"}` | 201 `{"id":81,"username":"isay","full_name":"Isay Ramos","role":"student"}` | Anyone |
| GET | `/api/users/me` | The signed-in user | – | `{"id":1,"username":"student01",…}` | Any user |
| PUT | `/api/users/me/password` | Change password; signs out other devices | `{"current_password":"…","new_password":"…"}` | 204 | Any user |
| POST | `/api/session` | Sign in | `{"username":"…","password":"…"}` | 201 `{"id":1,…}` | Anyone |
| DELETE | `/api/session` | Sign out | – | 204 | Anyone |
| GET | `/api/classes` | Own classes | – | `[{"id":1,"course_code":"ELEC 4",…}]` | Any user |
| POST | `/api/classes` | Create a class | `{"course_code":"ELEC 4","title":"Python","section":"BSIT 4A","term":"1st Sem 2026-2027","transmutation":"base50"}` | 201 `{"id":21,"join_code":"K7QX2M","criteria":[…]}` | Instructor |
| GET | `/api/classes/:id` | Class and its setup | – | `{"id":1,"criteria":[…],…}` | Owner, enrolled student |
| PUT | `/api/classes/:id` | Edit class details | Same as POST | `{"id":1,…}` | Owner |
| DELETE | `/api/classes/:id` | Delete a class | – | 204 | Owner |
| PUT | `/api/classes/:id/criteria` | Replace the criteria | `{"criteria":[{"id":1,"name":"Midterm","weight":50,"children":[…]},…]}` | `{"id":1,"criteria":[…],…}` | Owner |
| POST | `/api/classes/:id/assessments` | Add an assessment | `{"name":"Quiz 5","max_score":20,"criterion_id":2}` | 201 `{"id":201,"name":"Quiz 5",…}` | Owner |
| PUT | `/api/assessments/:id` | Edit an assessment | Same as POST | `{"id":201,…}` | Owner |
| DELETE | `/api/assessments/:id` | Delete an assessment and its scores | – | 204 | Owner |
| GET | `/api/classes/:id/students` | Scores and grades of the class | – | `[{"id":1,"name":"Abalos, Althea","scores":{"1":15},"percent":85.77,"point":2.0,"remark":"Passed",…}]` | Owner |
| POST | `/api/classes/:id/students` | Add a student | `{"student_no":"23-LN-0100","last_name":"Ramos","first_name":"Isay"}` | 201 `{"student":{…},"percent":…}` | Owner |
| GET | `/api/classes/:id/students/:id` | One grade with its computation | – | `{"student":{…},"percent":85.77,"point":2.0,"breakdown":{…}}` | Owner, that student |
| PUT | `/api/classes/:id/students/:id` | Change scores; `null` removes one | `{"scores":{"1":18,"2":null}}` | `{"student":{…},"percent":…}` | Owner |
| DELETE | `/api/classes/:id/students/:id` | Remove a student from the class | – | 204 | Owner |
| POST | `/api/enrollments` | Join a class | `{"class_code":"K7QX2M"}` | 201 `{"class_id":21}` | Student |
| POST | `/api/classes/:id/imports` | Run the pipeline on a `.csv` or `.xlsx` file | Form upload, field `file` | 201 `{"id":21,"status":"done","stages":[…],"rejected":[…]}` | Owner |
| GET | `/api/pipeline-runs` | Latest 50 runs | – | `[{"id":21,"status":"done","rejected":3,…}]` | Instructor |
| GET | `/api/pipeline-runs/:id` | One run with stages and rejected rows | – | `{"id":21,"stages":[…],"rejected":[…]}` | Owner |
| GET | `/api/classes/:id/statistics` | Average, median, passing and distribution | – | `{"mean":86.36,"median":86.17,"distribution":[…],…}` | Owner |
| GET | `/api/classes/:id/chart` | Distribution chart | – | PNG image | Owner |
| GET | `/api/classes/:id/report.csv` | Grade report | – | CSV file | Owner |
| GET | `/api/classes/:id/template.csv` | Import template with the class list | – | CSV file | Owner |
| GET | `/api/classes/:id/report.xlsx` | Formatted class record | – | Excel file | Owner |
| GET | `/api/classes/:id/template.xlsx` | Import template as a workbook | – | Excel file | Owner |

## 9. External APIs

| API | Purpose | Key |
|---|---|---|
| [QuickChart](https://quickchart.io/documentation/) | Draws the bar chart of students per final grade | Not needed |

The server calls it in `services/charts.py` with a 6-second timeout. Only the counts per grade are sent, never names or student numbers. Images are cached in `data/cache`. When QuickChart is slow or down, the page shows a message and the table with the same numbers.

Payments: none. This system does not collect money.

## 10. Installation and run

```
git clone https://github.com/itshawnisla/class-record-analyzer.git
cd class-record-analyzer
python -m venv .venv
.venv\Scripts\activate          (macOS/Linux: source .venv/bin/activate)
pip install -r requirements.txt
pip list
copy .env.example .env          (macOS/Linux: cp .env.example .env)
python -m unittest discover -s tests -v
python -m scripts.seed
python -m pipeline.run
flask --app app run
```

Open http://127.0.0.1:5000. `python app.py` also works. If port 5000 is already used, change `FLASK_RUN_PORT` in `.env`.

`python -m http.server` cannot run this system, because it only sends files and does not run Python code.

## 11. Environment variables

| Name | Required | Purpose |
|---|---|---|
| `SECRET_KEY` | Yes, when deployed | Signs the session cookie. If blank, everyone is signed out when the server restarts |
| `INSTRUCTOR_SIGNUP_CODE` | To register instructors | Stops students from signing up as instructors. Blank closes instructor sign-up |
| `DATABASE_PATH` | No | SQLite file. Default: `data/gradebook.db` |
| `SESSION_COOKIE_SECURE` | No | `1` on an HTTPS host |
| `FLASK_RUN_PORT` | No | Local port. Default: 5000 |
| `SCHOOL_CAMPUS` | No | Campus line under the university name on printed and Excel reports |
| `SCHOOL_COLLEGE` | No | College line under the campus |

## 12. Database setup and sample data

Tables are created automatically from `services/schema.sql`.

```mermaid
erDiagram
    users |o--o| students : "account of"
    users ||--o{ classes : teaches
    classes ||--o{ enrollments : has
    students ||--o{ enrollments : has
    classes ||--o{ criteria : has
    criteria |o--o{ criteria : contains
    criteria ||--o{ assessments : groups
    assessments ||--o{ scores : has
    students ||--o{ scores : earns
    classes ||--o{ grades : has
    students ||--o{ grades : receives
    classes ||--o{ pipeline_runs : has
    pipeline_runs ||--o{ pipeline_stages : logs
    pipeline_runs ||--o{ rejected_rows : lists
```

`python -m scripts.seed` fills an empty database. The server also does this when it starts with an empty database. `python -m scripts.seed --reset` **deletes everything** and starts again.

| Role | Sample users |
|---|---|
| Instructor | 20 |
| Student | 60 |

| Table | Records |
|---|---|
| `users` | 80 |
| `students` | 60 |
| `classes` | 20 |
| `enrollments` | 480 |
| `criteria` | 160 |
| `assessments` | 200 |
| `scores` | 4113 |
| `grades` | 480 |
| `pipeline_runs` | 20 |
| `pipeline_stages` | 120 |
| `rejected_rows` | 60 |

All names and numbers are made up, and passwords are stored hashed. Test accounts, all with the password `Sample!2026`:

| Username | Role |
|---|---|
| `instructor01` to `instructor20` | Instructor with one class each |
| `student01` to `student60` | Student |

Sample files in `data/raw`: `scores_sample.csv` has 27 rows, 3 of them with mistakes. `scores_wrong_column.csv` makes the run fail at Validate. Both work with any newly created class.

## 13. Testing

```
python -m unittest discover -s tests -v
```

106 tests cover every pipeline stage (positive, negative and boundary cases), class methods and overridden methods, custom exceptions, API status codes and permissions, the sample data, QuickChart replaced with a fake, and the revision features: INC, Excel import and export, and the printable report (`tests/test_revision.py`). Full output: [docs/test-results.txt](docs/test-results.txt).

![Test results](docs/screenshots/test-results.png)

## 14. Deployment

Platform: Render, free plan, set up by `render.yaml`.

1. Push the repository to GitHub.
2. In Render choose **New**, then **Blueprint**, and pick the repository.
3. Enter a value for `INSTRUCTOR_SIGNUP_CODE` when asked. Render creates `SECRET_KEY`.
4. After the build, open the URL and test a sign-in, an import and the statistics chart.
5. Put the URL at the top of this README and in the repository's About box.

Later updates deploy by themselves: install the Render GitHub app on the repository and keep **Auto-Deploy** on **On Commit**. Every merge into `main` then rebuilds and restarts the live site, so do not merge right before or during a presentation.

Free-plan limits:

- The service sleeps after 15 minutes without visitors and needs about a minute to wake. Open it before presenting.
- There is no permanent disk. New accounts and classes are lost when the service restarts. The sample data is created during the build, so it is always there.

## 15. AI slop vs. engineered

The `/compare` page shows this comparison in the system. The slop version is in [ai-slop](ai-slop) and is never deployed as a page.

| | Before | After |
|---|---|---|
| Desktop | ![Before](static/img/compare/slop-desktop.png) | ![After](static/img/compare/final-desktop.png) |
| Phone | ![Before](static/img/compare/slop-phone.png) | ![After](static/img/compare/final-phone.png) |

| Area | Slop | Engineered |
|---|---|---|
| Code structure | One function reads, computes and writes | Six stages, with domain classes and services in separate modules |
| Readability | Names like `d`, `r` and `res`; weights typed into the formula | Named functions, and criteria stored as data |
| Validation | None | Columns, student numbers, names and score limits are checked on the server |
| Error handling | One bad cell crashes the import | Bad rows are rejected with a reason; the rest are saved |
| Security | No sign-in; formulas in names reach the report | Hashed passwords, roles, ownership checks, `?` placeholders in SQL |
| Accessibility | Pale text, clickable divs, no labels | Labels, keyboard tabs, visible focus, readable contrast |
| Responsiveness | Fixed four-column grid that overflows on a phone | The layout wraps; wide tables scroll inside their own box |
| Performance | Loads a UI library and icon font from a CDN | One stylesheet, small scripts, cached charts |
| Tests | None; passes 1 of 10 checks | 106 tests; passes 10 of 10 checks |
| Documentation | None | README, pipeline diagram and architecture page |

Proof: `python ai-slop/compare_tests.py` runs the same ten checks on both. Output: [docs/slop-test-results.txt](docs/slop-test-results.txt).

## 16. AI usage disclosure

| Tool | Used for |
|---|---|
| Claude Code (Anthropic) | Wrote the application code, tests, sample data, interface, architecture page and this README from the case study requirements. It also wrote the slop version, as an example of unreviewed output |

Changes made by the members are listed in section 17. The commit history and pull requests show who made each one.

## 17. Contributors

Section: IV-BSIT-A

| Name | GitHub username | Role |
|---|---|---|
| Shawn Isla M. Dela Cruz | [itshawnisla](https://github.com/itshawnisla) | Project lead, repository and deployment |
| Jericho M. Lao | [yura0143](https://github.com/yura0143) | Validation: added `missed` as a missing-score mark ([PR #4](https://github.com/itshawnisla/class-record-analyzer/pull/4)) |
| Jean Toney Cantor | [cantorjeantoney-code](https://github.com/cantorjeantoney-code) | Grading scale: source note in `models/scale.py` ([PR #5](https://github.com/itshawnisla/class-record-analyzer/pull/5)) |
