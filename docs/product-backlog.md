# PracticeMode Product Backlog

The backlog reflects the accepted Sprint 1 scope and Sprint 2 design. The 16 MVP stories form the end-to-end practice workflow; stretch and out-of-scope stories are retained to keep prioritisation explicit.

Sprint 3 delivered the import, review and practice workflow (10 of the 16 MVP stories). Sprint 4 delivered the other six MVP stories and stretch story US-15. Sprint 5 delivered the remaining stretch stories (US-19, US-21, US-24), US-14 from the out-of-scope list, and PDF form import. A story is Done once its tests pass, a teammate has reviewed its pull request, and it is merged into `main`. Every story below is Done.

## MVP

| ID | Persona | Story | Status |
| --- | --- | --- | --- |
| US-01 | All roles | Access the role-appropriate workspace securely. | Done in Sprint 3. Sprint 4 change: learners create an account with a username, display name and password (no email), and their practice history follows the account |
| US-02 | Learner | Search approved practice forms by keyword and category. | Done in Sprint 3: keyword and multi-category search, learner home |
| US-03 | Learner | Request an instructor assistance session. | Done in Sprint 4: request with time slot and note, confirmation and status |
| US-04 | Form Reviewer | Inspect awaiting-review forms and extracted field metadata. | Done in Sprint 3: review queue and form inspection screens |
| US-05 | Instructor | View authorised assistance requests. | Done in Sprint 4: instructor queue, accept with meeting details, complete or cancel |
| US-08 | Learner | Autosave an unfinished practice attempt. | Done in Sprint 3: autosave, resume and save-failure warnings |
| US-09 | Learner | View original labels and available translated guidance. | Done in Sprint 4: guidance-language picker, translations beside the original, missing translations named |
| US-10 | Form Reviewer | Compare an extracted form with its stored source reference. | Done in Sprint 3: source link and availability flag; no automatic re-check yet |
| US-11 | Learner | Edit answers in an approved practice copy. | Done in Sprint 3: practice workspace on approved forms only |
| US-12 | Learner | Open contextual field hints. | Done in Sprint 4: per-question hints; fields without one show no control |
| US-16 | Form Reviewer | Receive a notification when a form awaits review. | Done in Sprint 3: new-import notifications |
| US-17 | Form Reviewer | Approve or reject a pending form and record the outcome. | Done in Sprint 3: approve, or reject with a required reason |
| US-18 | Learner | View fictional preparation information. | Done in Sprint 4: checklist before starting, examples marked fictional, empty case stated |
| US-22 | Instructor | Filter authorised learner progress. | Done in Sprint 4: unfinished, repeated-error and frequent-hint filters, limited to learners whose request the instructor accepted |
| US-25 | Form Reviewer | Import a supported form schema for human verification. | Done in Sprint 3: browser extension import with server-side validation. Sprint 5: PDF forms can be imported too, from their fillable fields or page layout |
| US-26 | Learner | Complete an attempt and receive validation feedback. | Done in Sprint 3: completion with per-field feedback |

## Stretch

| ID | Persona | Story | Status |
| --- | --- | --- | --- |
| US-15 | Learner | View a requested form's preparation or review status. | Done in Sprint 4: learners request a form by link and follow it from received to ready to practise. Later: a learner can send the blank PDF instead, and its questions become a practice copy awaiting review |
| US-19 | Learner | Compare guided and independent attempts. | Done in Sprint 5: My practice compares a completed guided attempt with an independent one on the same form (issues and hints viewed) |
| US-21 | Learner | Save favourite forms. | Done in Sprint 5: a star on each form and a Favourites page, kept on the learner's account |
| US-24 | Form Reviewer | Track learner-reported form issues from investigation to resolution. | Done in Sprint 5: learners report a problem in a form or a question; reviewers investigate, resolve or decline it with a response |

## Also implemented in Sprint 4 (requested during the sprint)

- **Form versions for learners:** each published version is numbered; learners see what changed in each and can still read a version they practised after it was replaced.
- **Form deletion by reviewers:** deletes every version of a form; a form learners have practised is withdrawn instead and their results are kept.

## Also implemented in Sprint 5

- **US-14 review before submitting** (moved in from out of scope): every answer on one page with unanswered questions and problems marked, editing from the review, and submitting only from there.
- **Progress and time estimate:** forms with 6 or more questions show "Question N of M" and the time left, from past completed attempts.
- **PDF form import:** a Form Reviewer uploads a blank PDF form; its questions are read from its fillable fields or page layout and wait for review.
- **Quality:** CI runs the backend, frontend and extension tests on every pull request, plus an import-to-submission journey test.

## Out of scope for the MVP

US-06 workshop/session-code creation, US-07 recording playback, US-13 dedicated required-field explanation, US-20 alternative layouts, and US-23 instructor private notes. (US-14 was later built in Sprint 5.)

## Reviewer acceptance checks

- Queue and preview return no protected review data to a signed-out or non-reviewer caller.
- An awaiting form exposes its source URL and field labels, types, required flags, and validation metadata.
- Rejecting a form without a reason fails with `400` and leaves it awaiting review.
- A decision records the reviewer and timestamp. Repeating it returns `409` and changes nothing.
- Schema import creates an awaiting-review notification; imports with answer data or duplicate field positions fail with `400`.
