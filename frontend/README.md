# PracticeMode frontend

React + Vite client for the Django API. The dev server proxies `/api` to `http://localhost:8000` (set `API_TARGET` to use another backend), so the session and CSRF cookies work without CORS.

## UI stack

- **Tailwind CSS v4** through `@tailwindcss/vite`. Design tokens (colours, radius, font) live in `src/index.css` as CSS variables, following the shadcn/ui convention. Change the palette there, not in components.
- **shadcn/ui-style components** in `src/components/ui` (button, card, input, badge, alert, table, tabs, dialog, progress, skeleton). They are copied into the project in the shadcn way and built with `class-variance-authority`, `tailwind-merge` and Radix primitives (`@radix-ui/react-alert-dialog`, `@radix-ui/react-slot`).
- **Lucide** icons, **Sonner** toasts, and **Inter** (self-hosted through `@fontsource-variable/inter`, so no third-party font requests are made).
- **Layout:** a sidebar on wide screens and a top bar on phones (`src/components/app-shell.jsx`). Every page works at a 360 px width.

## Run

```bash
npm install
npm run dev      # http://localhost:5173 (start the Django server on :8000 first)
npm test         # Vitest unit tests; the API is mocked
npm run build    # production bundle in dist/
```

The screens need the Django backend from the project root running on port 8000 (see the [main README](../README.md#getting-started)).

## Screens

Every route is a hash route (`#/...`). Signed-in users only reach their own role's screens; any other route sends them to their home.

| Route | Who | Stories | API |
| --- | --- | --- | --- |
| Sign in, Create account | everyone | US-01 | `GET /api/session`, `POST /api/login`, `POST /api/register`, `POST /api/logout` |
| `#/instructor-signup` | signed out | (instructor accounts) | `POST /api/instructor-signup` |
| `#/forms`: practice forms | Learner | US-02, US-21 | `GET /api/forms?keyword=&category=`, `PUT`/`DELETE /api/forms/<id>/favorite` |
| `#/forms/<id>`: practice workspace | Learner | US-08, US-09, US-11, US-12, US-14, US-18, US-24, US-26, US-03 | `GET /api/forms/<id>`, `POST /api/attempts`, `PATCH` answers, `GET .../check`, `POST .../completion`, `POST .../hint-views`, `GET /api/forms/<id>/versions`, `POST /api/form-reports`, `POST /api/assistance-requests` |
| `#/favorites` | Learner | US-21 | `GET /api/favorites` |
| `#/history`: My practice | Learner | US-19 (and learner accounts) | `GET /api/attempts` |
| `#/sessions`: My sessions | Learner | US-03 | `GET /api/assistance-requests`, `POST .../cancel` |
| `#/requests`: Request a form | Learner | US-15 | `GET`/`POST /api/form-requests` (JSON for a link, multipart for a PDF form) |
| `#/review`: form review dashboard | Form Reviewer | US-04, US-16 | `GET /api/review/forms?status=`, `GET /api/review/notifications` |
| `#/review/<id>`: form inspection | Form Reviewer | US-04, US-10, US-17, US-09, US-12, US-18 | `GET`/`PATCH /api/review/forms/<id>`, the `/fields` routes, `POST .../preview-check`, guidance, AI draft and checklist routes, `POST .../decision`, `POST .../revisions`, `DELETE` |
| `#/import`: Import a PDF | Form Reviewer | US-25 (PDF forms) | `POST /api/review/forms/pdf` |
| `#/intake`: learner requests | Form Reviewer | US-15 | `GET /api/review/form-requests?status=`, `POST .../link`, `POST .../decline` |
| `#/changes`: change requests | Form Reviewer | US-24 | `GET /api/review/change-requests?status=`, `POST .../{investigate,resolve,decline}` |
| `#/instructors` | Form Reviewer | (instructor accounts) | `GET`/`POST /api/review/instructors`, `POST .../{approve,decline,remove,restore}` |
| `#/insights`, `#/insights/<id>`: practice insights | Form Reviewer | (supports US-10, US-17) | `GET /api/review/analytics?days=`, `GET /api/review/analytics/forms/<id>` |
| `#/instructor`: assistance requests | Instructor | US-05 | `GET /api/assistance-requests?status=`, `PATCH .../schedule`, `POST .../complete`, `POST .../cancel`, `GET`/`PATCH /api/instructor/profile` |
| `#/progress`: learner progress | Instructor | US-22 | `GET /api/progress?...` |
| `#/published`: forms | Instructor | (change requests) | `GET /api/instructor/forms`, `GET`/`POST /api/instructor/change-requests` |

- **Accounts:** learners create an account with a username, a display name and a password (no email). Staff and instructors sign in with a username and password and land on the workspace for their role.
- **Practice forms:** totals (available, in progress, submitted), keyword search, category filter pills, a star to add a form to Favourites, and cards that offer Practise, Continue or View result.
- **Practice workspace:**
  - numbered questions, with a "Saved ✓" status under each answer (`src/features/autosave`) and a side panel with progress on required questions and an overall save status
  - on forms with 6 or more questions, a sticky bar with "Question N of M" and the time left (`QuestionProgress.jsx`)
  - hints, a guidance language, the preparation checklist, the version and its history, "Report a problem" and "Ask an instructor"
  - **Review answers** (`ReviewAnswers.jsx`, US-14) shows every answer on one page with problems from `GET /api/attempts/<id>/check`; **Edit** returns to a question, and **Submit attempt** submits. Submitting with required questions unanswered asks first
  - after completion, a summary links each issue to its field, and the answers lock
- **My practice:** every attempt, with **Continue** or the result, and a comparison of a guided attempt with an independent one on the same form (US-19).
- **Form review:** counts by status, a "New imports" panel and a queue with status tabs. The inspection page has the source link (with a warning when it was unreachable), the field editor, a learner preview with **Check answers**, guidance and checklist editors, AI drafts, revise and delete, and approve or reject with confirmation.
- **Request a form:** a **Web page link** / **PDF form** choice. With a PDF, the learner uploads the blank form and the link where it is published; the page reports how many questions were read, and the request is listed as "Being checked".
- **Import a PDF:** upload a blank PDF form with its source link; the page shows how its questions were read before opening it in review.
- **Practice insights:** counts only. Totals, attempts per day (7, 14 or 30 days), a per-form table, and for each form the questions learners miss most, by rule. No learner names or answers are requested or shown.
- The open attempt for each form is also remembered in `localStorage` per learner (`attemptStore.js`), so reopening a form resumes it straight away.
- The server enforces every permission. The client only routes each role to its own screens.

## Layout

```
src/index.css             Tailwind entry and design tokens
src/components/ui/        shadcn/ui-style primitives
src/components/           app shell, page header, stat card, empty state, brand
src/api/                  client.js (fetch, CSRF, FormData uploads) and one module per area:
                          session, catalog, favorites, attempts, review, analytics,
                          assistance, formRequests, formReports, instructors
src/features/auth         SignIn
src/features/catalog      Catalog (learner home)
src/features/favorites    Favorites, FavoriteButton (US-21)
src/features/history      PracticeHistory with the attempt comparison (US-19)
src/features/practice     PracticeForm, Question, FieldInput, QuestionProgress, ReviewAnswers,
                          PreparationChecklist, VersionHistory, FormReports, practiceApi, attemptStore
src/features/autosave     US-08 hooks and status
src/features/assistance   AssistancePanel, MySessions, RequestQueue, RequestDetail, LearnerProgress
src/features/requests     RequestForm (learners), ReviewRequests (reviewers) for US-15
src/features/review       ReviewQueue, ReviewDetail, FieldEditor, FormPreview, GuidanceEditor,
                          ChecklistEditor, AIDrafts, ImportPdf
src/features/instructors  InstructorSignUp, ManageInstructors, ChangeRequests, InstructorForms,
                          ReportProblem, DefaultMeetingLink
src/features/analytics    Insights, ActivityChart
src/lib/                  useHashRoute, utils (cn), format
```
