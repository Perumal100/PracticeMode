// US-11 practise an approved form, US-08 autosave and resume, US-26 complete
// and see validation feedback, US-12 hints, US-09 translated guidance, US-18
// preparation checklist, US-03 ask an instructor for help, US-14 review answers
// before submitting, and progress with a time estimate on long forms.
import { AlertCircle, CheckCircle2, CircleAlert, CloudOff, Languages, Loader2, RefreshCw, RotateCcw, ShieldCheck } from 'lucide-react';
import { useEffect, useMemo, useRef, useState } from 'react';
import { PageHeader } from '@/components/page-header.jsx';
import { Alert, AlertDescription, AlertTitle } from '@/components/ui/alert.jsx';
import {
  AlertDialog, AlertDialogAction, AlertDialogCancel, AlertDialogContent, AlertDialogDescription,
  AlertDialogFooter, AlertDialogHeader, AlertDialogTitle,
} from '@/components/ui/alert-dialog.jsx';
import { StatusBadge } from '@/components/ui/badge.jsx';
import { Button } from '@/components/ui/button.jsx';
import { Card, CardContent, CardDescription, CardFooter, CardHeader, CardTitle } from '@/components/ui/card.jsx';
import { NativeSelect } from '@/components/ui/input.jsx';
import { Progress } from '@/components/ui/progress.jsx';
import { Skeleton } from '@/components/ui/skeleton.jsx';
import { attemptForForm, listMyAttempts as defaultListMyAttempts } from '../../api/attempts.js';
import { getForm as defaultGetForm } from '../../api/catalog.js';
import AssistancePanel from '../assistance/AssistancePanel.jsx';
import { AutosaveStatus, useAutosave, useResumeAttempt } from '../autosave/index.js';
import FormReports from './FormReports.jsx';
import { ORIGINAL_LANGUAGE, formHasLanguage, guidanceFor, rememberLanguage, storedLanguage } from './guidance.js';
import PreparationChecklist from './PreparationChecklist.jsx';
import Question, { messagesByField } from './Question.jsx';
import QuestionProgress, { LONG_FORM_QUESTIONS } from './QuestionProgress.jsx';
import ReviewAnswers from './ReviewAnswers.jsx';
import VersionHistory from './VersionHistory.jsx';
import { checkAttempt as defaultCheckAttempt, completeAttempt as defaultCompleteAttempt, recordHintView as defaultRecordHintView, startAttempt as defaultStartAttempt } from './practiceApi.js';
import { rememberAttempt, storedAttempt } from './attemptStore.js';

const FORM_ERRORS = {
  403: 'This form is not available for practice. It may still be awaiting review or may have been rejected.',
  404: 'This practice form does not exist.',
  410: 'This form was updated to match the real form. Practise the new version instead.',
};
const FORM_REMOVED = 'A Form Reviewer removed this form, so it can no longer be practised.';
const START_ERRORS = {
  403: 'This form is not available for practice. It may still be awaiting review or may have been rejected.',
  422: 'This form contains questions PracticeMode cannot check yet, so it cannot be practised.',
};

const answered = (value) => value !== null && value !== undefined && value !== '' && value !== false;

// US-09: the language of the guidance. Labels and answers are never changed by it.
function LanguagePicker({ languages, value, onChange }) {
  return (
    <div className="flex items-center gap-2">
      <label htmlFor="guidance-language" className="whitespace-nowrap text-[13px] font-medium text-muted-foreground">Guidance language</label>
      <NativeSelect id="guidance-language" value={value} onChange={(e) => onChange(e.target.value)} className="w-36">
        {languages.map((item) => <option key={item.code} value={item.code} lang={item.code}>{item.name}</option>)}
      </NativeSelect>
    </div>
  );
}

// `attemptId` opens one attempt from the learner's history; otherwise the
// account's newest attempt on this form is resumed.
export default function PracticeForm({ formId, attemptId, user, onBack, onOpenForm, api = {} }) {
  const getForm = api.getForm ?? defaultGetForm;
  const startAttempt = api.startAttempt ?? defaultStartAttempt;
  const listMyAttempts = api.listMyAttempts ?? defaultListMyAttempts;
  const [form, setForm] = useState({ status: 'loading', data: null, error: null });
  const [attempt, setAttempt] = useState(() => (attemptId ? { id: attemptId, status: 'IN_PROGRESS' } : undefined));
  const [start, setStart] = useState({ busy: false, error: null });
  const [languageCode, setLanguageCode] = useState(storedLanguage);

  useEffect(() => {
    let cancelled = false;
    getForm(formId).then(
      (data) => !cancelled && setForm({ status: 'ready', data, error: null }),
      (error) => !cancelled && setForm({
        status: 'error', data: null, replacedBy: error?.body?.replacedBy,
        error: error?.code === 'FORM_REMOVED' ? FORM_REMOVED : FORM_ERRORS[error?.status] ?? 'The form could not be loaded. Please try again.',
      }),
    );
    return () => { cancelled = true; };
  }, [formId, getForm]);

  useEffect(() => {
    if (attempt !== undefined) return undefined;
    let cancelled = false;
    listMyAttempts().then(
      (history) => {
        if (cancelled) return;
        const found = attemptForForm(history, formId);
        setAttempt(found ? { id: found.id, status: found.status } : null);
      },
      // Offline or failing history: fall back to what this browser remembers.
      () => !cancelled && setAttempt(storedAttempt(user.id, formId)),
    );
    return () => { cancelled = true; };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [formId, listMyAttempts, user.id]);

  function openAttempt(id, status = 'IN_PROGRESS') {
    rememberAttempt(user.id, formId, id, status);
    setAttempt(id ? { id, status } : null);
  }

  async function begin() {
    setStart({ busy: true, error: null });
    try {
      const created = await startAttempt(formId);
      setStart({ busy: false, error: null });
      openAttempt(created.id);
    } catch (error) {
      setStart({ busy: false, error: START_ERRORS[error?.status] ?? 'The practice attempt could not be started. Please try again.' });
    }
  }

  const breadcrumb = [{ label: 'Practice forms', onClick: onBack }, { label: form.data?.title ?? 'Form' }];

  if (form.status === 'loading' || (form.status === 'ready' && attempt === undefined)) {
    return (
      <>
        <PageHeader title={<Skeleton className="h-7 w-64" />} breadcrumb={[{ label: 'Practice forms', onClick: onBack }, { label: '…' }]} />
        <Skeleton className="h-80 rounded-lg" />
      </>
    );
  }
  if (form.status === 'error') {
    return (
      <>
        <PageHeader title={form.replacedBy ? 'This form was updated' : 'Form unavailable'} breadcrumb={[{ label: 'Practice forms', onClick: onBack }, { label: 'Unavailable' }]} />
        {form.replacedBy
          ? <Alert variant="info"><RefreshCw />{form.error}</Alert>
          : <Alert variant="destructive"><AlertCircle />{form.error}</Alert>}
        <div className="mt-4 flex flex-wrap gap-2">
          {form.replacedBy && onOpenForm && <Button onClick={() => onOpenForm(form.replacedBy)}>Open the updated form</Button>}
          <Button variant="outline" onClick={onBack}>Back to practice forms</Button>
        </div>
      </>
    );
  }

  const fields = form.data.fields;
  const required = fields.filter((f) => f.required).length;
  const languages = form.data.guidance_languages ?? [];
  const chosen = languages.find((item) => item.code === languageCode) ?? { code: ORIGINAL_LANGUAGE, name: 'English' };
  const translating = chosen.code !== ORIGINAL_LANGUAGE;
  const replaced = form.data.status === 'SUPERSEDED';
  const removed = form.data.status === 'WITHDRAWN';
  const translated = translating && formHasLanguage(fields, chosen.code);
  const language = { ...chosen, partial: translated };

  function chooseLanguage(code) {
    rememberLanguage(code);
    setLanguageCode(code);
  }

  return (
    <>
      <PageHeader
        title={form.data.title}
        breadcrumb={breadcrumb}
        meta={attempt && <StatusBadge status={attempt.status} />}
        description={`${fields.length} question${fields.length === 1 ? '' : 's'}, ${required} required${form.data.version ? `, version ${form.data.version}` : ''}`}
        actions={languages.length > 1 && <LanguagePicker languages={languages} value={chosen.code} onChange={chooseLanguage} />}
      />
      {replaced && (
        <Alert variant="info" className="mb-4">
          <RefreshCw />
          <div className="flex flex-1 flex-wrap items-center justify-between gap-3">
            <span>This is version {form.data.version}, which you practised. The form has since been updated to match the real form.</span>
            {onOpenForm && <Button size="sm" variant="outline" onClick={() => onOpenForm(form.data.replaced_by)}>Open the current version</Button>}
          </div>
        </Alert>
      )}
      {removed && (
        <Alert variant="warning" className="mb-4">
          <AlertCircle />A Form Reviewer removed this form. Your answers and results are kept, but they can no longer be changed or submitted.
        </Alert>
      )}
      {(form.data.version > 1 || replaced) && <div className="mb-4"><VersionHistory formId={form.data.id} version={form.data.version} getFormVersions={api.getFormVersions} /></div>}
      {translating && !translated && (
        <Alert variant="info" className="mb-4">
          <Languages />This form has no guidance in {chosen.name} yet. Labels and hints are shown in the original language.
        </Alert>
      )}
      {attempt ? (
        <AttemptView
          key={attempt.id}
          attemptId={attempt.id}
          form={form.data}
          language={language}
          locked={removed}
          canRestart={!replaced && !removed}
          api={api}
          onCompleted={() => openAttempt(attempt.id, 'COMPLETED')}
          onRestart={() => openAttempt(null)}
        />
      ) : (
        <div className="grid gap-6 lg:grid-cols-[minmax(0,1fr)_320px]">
          <div className="min-w-0 space-y-4">
          <PreparationChecklist items={form.data.checklist} />
          <Card>
            <CardHeader>
              <CardTitle>What this form asks for</CardTitle>
              <CardDescription>Look through the questions first. Have made-up sample details ready.</CardDescription>
            </CardHeader>
            <ol className="divide-y">
              {fields.map((field) => (
                <li key={field.id} className="flex items-center justify-between gap-3 px-5 py-2.5 text-sm">
                  <span>
                    {field.label}
                    {guidanceFor(field, language.code).translatedLabel && (
                      <span lang={language.code} dir="auto" className="block text-[13px] text-muted-foreground">{guidanceFor(field, language.code).translatedLabel}</span>
                    )}
                  </span>
                  {field.required && <span className="text-xs text-muted-foreground">Required</span>}
                </li>
              ))}
            </ol>
          </Card>
          </div>
          <div className="h-fit space-y-3 lg:sticky lg:top-10">
          <Card>
            <CardContent className="space-y-4 pt-5">
              <div className="flex gap-3 text-sm">
                <ShieldCheck className="mt-0.5 size-4 shrink-0 text-primary" />
                <p className="text-muted-foreground">This is a practice copy. Your answers save automatically and are never sent to the real website.</p>
              </div>
              {start.error && <Alert variant="destructive"><AlertCircle />{start.error}</Alert>}
              {replaced || removed ? (
                <p className="text-sm font-medium">This version can no longer be started.</p>
              ) : (
                <Button className="w-full" size="lg" onClick={begin} disabled={start.busy}>
                  {start.busy && <Loader2 className="animate-spin motion-reduce:animate-none" />}Start practice
                </Button>
              )}
            </CardContent>
          </Card>
          <FormReports form={form.data} canReport={!replaced && !removed} api={api.formReports} />
          </div>
        </div>
      )}
    </>
  );
}

function SaveSummary({ statuses }) {
  const states = Object.values(statuses).map((s) => s.state);
  const failed = states.filter((s) => s === 'error').length;
  if (failed) return <p className="flex items-center gap-2 text-sm font-medium text-destructive"><CloudOff className="size-4" />{failed} answer{failed === 1 ? '' : 's'} not saved</p>;
  if (states.some((s) => s === 'pending' || s === 'saving')) return <p className="flex items-center gap-2 text-sm text-muted-foreground"><Loader2 className="size-4 animate-spin motion-reduce:animate-none" />Saving…</p>;
  if (states.length) return <p className="flex items-center gap-2 text-sm text-success"><CheckCircle2 className="size-4" />All changes saved</p>;
  return <p className="text-sm text-muted-foreground">Answers save automatically as you go.</p>;
}

function AttemptView({ attemptId, form, language, locked = false, canRestart = true, api, onCompleted, onRestart }) {
  const completeAttempt = api.completeAttempt ?? defaultCompleteAttempt;
  const recordHintView = api.recordHintView ?? defaultRecordHintView;
  const checkAttempt = api.checkAttempt ?? defaultCheckAttempt;
  const resume = useResumeAttempt(attemptId, api.getAttempt ? { getAttempt: api.getAttempt } : undefined);
  const [values, setValues] = useState({});
  const [result, setResult] = useState(null);
  const [submit, setSubmit] = useState({ requested: false, busy: false, error: null });
  const [confirmOpen, setConfirmOpen] = useState(false);
  // US-14: null while answering; otherwise the review step and its check.
  const [review, setReview] = useState(null);
  const [focusAfterEdit, setFocusAfterEdit] = useState(null);
  const [current, setCurrent] = useState(null);
  const checkRequest = useRef(0);
  const completed = resume.isCompleted || Boolean(result);
  const { statuses, queueSave, flush, retry } = useAutosave({
    attemptId,
    enabled: resume.status === 'ready' && !completed && !locked,
    ...(api.saveAnswer ? { saveAnswer: api.saveAnswer } : {}),
    ...(api.debounceMs !== undefined ? { debounceMs: api.debounceMs } : {}),
  });

  // US-08 AC-02: show the most recently saved answers.
  useEffect(() => {
    if (resume.status === 'ready') {
      setValues(resume.savedAnswers);
      if (resume.isCompleted) {
        setResult({ validationFeedback: resume.attempt.validationFeedback ?? [] });
        onCompleted();
      }
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [resume.status, resume.savedAnswers, resume.isCompleted, resume.attempt]);

  // Completion grades only saved answers, so wait for every queued save.
  useEffect(() => {
    if (!submit.requested) return;
    const states = Object.values(statuses).map((s) => s.state);
    if (states.some((s) => s === 'pending' || s === 'saving')) return;
    if (states.includes('error')) {
      setSubmit({ requested: false, busy: false, error: 'Some answers are not saved. Retry them before submitting.' });
      return;
    }
    setSubmit({ requested: false, busy: true, error: null });
    const done = (data) => {
      setResult(data);
      setSubmit({ requested: false, busy: false, error: null });
      onCompleted();
      window.scrollTo?.({ top: 0, behavior: 'smooth' });
    };
    completeAttempt(attemptId).then(done, (error) => {
      // 409: already completed; the stored result comes back unchanged.
      if (error?.status === 409 && error.body?.validationFeedback) done(error.body);
      else setSubmit({ requested: false, busy: false, error: error?.status === 403 || error?.status === 404 ? 'This attempt is no longer available.' : 'Your attempt could not be submitted. Please try again.' });
    });
  }, [submit.requested, statuses, attemptId, completeAttempt, onCompleted]);

  // US-14: check only saved answers, so wait for queued saves first. Answers
  // that failed to save are shown in the review as problems.
  useEffect(() => {
    if (review?.status !== 'waiting') return undefined;
    const states = Object.values(statuses).map((s) => s.state);
    if (states.some((s) => s === 'pending' || s === 'saving')) return undefined;
    // Moving to 'loading' re-runs this effect, so a counter (not a cleanup)
    // drops replies to a review the learner has since left.
    const request = ++checkRequest.current;
    const apply = (update) => setReview((r) => (r && request === checkRequest.current ? update : r));
    setReview({ status: 'loading', feedback: [] });
    checkAttempt(attemptId).then(
      (data) => apply({ status: 'ready', feedback: data.validationFeedback ?? [] }),
      () => apply({ status: 'error', feedback: [] }),
    );
    return undefined;
  }, [review?.status, statuses, attemptId, checkAttempt]);

  // "Edit" in the review goes back to the questions and puts the learner on that one.
  useEffect(() => {
    if (review || !focusAfterEdit) return;
    focusField(focusAfterEdit);
    setFocusAfterEdit(null);
  }, [review, focusAfterEdit]);

  const feedbackByField = useMemo(() => messagesByField(result?.validationFeedback), [result]);

  if (resume.status === 'loading') return <Skeleton className="h-96 rounded-lg" />;
  if (resume.status === 'error') {
    return (
      <EmptyResume message={resume.error} onRestart={onRestart} />
    );
  }

  const required = form.fields.filter((f) => f.required);
  const requiredDone = required.filter((f) => answered(values[f.id])).length;
  const unanswered = required.length - requiredDone;
  const issues = result?.validationFeedback ?? [];
  const labelOf = Object.fromEntries(form.fields.map((f) => [f.id, f.label]));
  const reviewing = Boolean(review) && !completed;
  const answeredCount = form.fields.filter((f) => answered(values[f.id])).length;
  const firstOpenIndex = form.fields.findIndex((f) => !answered(values[f.id]));
  const firstOpen = firstOpenIndex === -1 ? form.fields.length - 1 : firstOpenIndex;
  const showProgress = !completed && !locked && form.fields.length >= LONG_FORM_QUESTIONS;

  function change(fieldId, value) {
    setValues((current) => ({ ...current, [fieldId]: value }));
    queueSave(fieldId, value);
  }

  function requestSubmit() {
    setConfirmOpen(false);
    form.fields.forEach((field) => flush(field.id));
    setSubmit({ requested: true, busy: true, error: null });
  }

  function onSubmitClick(event) {
    event.preventDefault();
    if (!review) {
      // US-14: review every answer before the attempt is locked.
      form.fields.forEach((field) => flush(field.id));
      setReview({ status: 'waiting', feedback: [] });
      window.scrollTo?.({ top: 0, behavior: 'smooth' });
      return;
    }
    if (review.status === 'waiting' || review.status === 'loading') return;
    if (unanswered > 0) setConfirmOpen(true);
    else requestSubmit();
  }

  function leaveReview() {
    checkRequest.current += 1;
    setReview(null);
  }

  function editAnswer(fieldId) {
    leaveReview();
    setFocusAfterEdit(fieldId);
  }

  function focusField(fieldId) {
    if (review) {
      editAnswer(fieldId);
      return;
    }
    const el = document.getElementById(`field-${fieldId}`);
    el?.scrollIntoView?.({ behavior: 'smooth', block: 'center' });
    el?.focus({ preventScroll: true });
  }

  return (
    <form onSubmit={onSubmitClick} noValidate className="grid gap-6 lg:grid-cols-[minmax(0,1fr)_320px]">
      <div className="min-w-0 space-y-4">
        {result && (
          issues.length ? (
            <Alert variant="warning">
              <CircleAlert />
              <div>
                <AlertTitle>Attempt submitted. {issues.length} answer{issues.length === 1 ? ' needs' : 's need'} attention.</AlertTitle>
                <AlertDescription>
                  <ul className="mt-1.5 space-y-1">
                    {issues.map((issue) => (
                      <li key={`${issue.fieldId}-${issue.ruleType}`}>
                        <button type="button" className="font-medium underline underline-offset-2" onClick={() => focusField(issue.fieldId)}>{labelOf[issue.fieldId] ?? 'Question'}</button>
                        {': '}{issue.errorMessage}
                      </li>
                    ))}
                  </ul>
                </AlertDescription>
              </div>
            </Alert>
          ) : (
            <Alert variant="success"><CheckCircle2 /><AlertTitle>Attempt submitted. No problems were found.</AlertTitle></Alert>
          )
        )}
        {reviewing ? (
          <ReviewAnswers
            fields={form.fields}
            values={values}
            statuses={statuses}
            check={review.status === 'waiting' ? { status: 'loading', feedback: [] } : review}
            language={language}
            onEdit={editAnswer}
            onBack={leaveReview}
          />
        ) : (
        <>
        {showProgress && (
          <QuestionProgress
            total={form.fields.length}
            current={current ?? firstOpen}
            answeredCount={answeredCount}
            estimate={form.time_estimate}
          />
        )}
        <Card>
          <CardHeader className="flex-row items-center justify-between">
            <CardTitle>Questions</CardTitle>
            <span className="text-xs text-muted-foreground"><span className="text-destructive">*</span> required</span>
          </CardHeader>
          <div className="divide-y">
            {form.fields.map((field, index) => (
              <div key={field.id} onFocus={() => setCurrent(index)}>
              <Question
                field={field}
                number={index + 1}
                value={values[field.id]}
                disabled={completed || locked}
                messages={feedbackByField[field.id]}
                language={language}
                onChange={(v) => change(field.id, v)}
                onBlur={() => flush(field.id)}
                // Counted once per opening and never retried, so a view is not counted twice.
                onHintOpen={completed ? undefined : (fieldId) => { recordHintView(attemptId, fieldId).catch(() => {}); }}
              >
                <AutosaveStatus status={statuses[field.id]} onRetry={() => retry(field.id)} />
              </Question>
              </div>
            ))}
          </div>
        </Card>
        </>
        )}
      </div>

      <aside className="lg:sticky lg:top-10 lg:h-fit">
        <Card>
          <CardHeader>
            <CardTitle>{completed ? 'Result' : reviewing ? 'Ready to submit?' : 'Your progress'}</CardTitle>
            <CardDescription>{required.length ? `${requiredDone} of ${required.length} required questions answered` : 'No required questions'}</CardDescription>
          </CardHeader>
          <CardContent className="space-y-4">
            <Progress value={requiredDone} max={required.length || 1} label="Required questions answered" />
            {reviewing && <p className="text-sm text-muted-foreground">Check your answers on the left. Use Edit to change one, or submit when you are happy.</p>}
            {completed
              ? <p className="text-sm text-muted-foreground">{issues.length ? `${issues.length} issue${issues.length === 1 ? '' : 's'} found. Answers are locked; start a new attempt to try again.` : 'Every answer passed the form’s checks.'}</p>
              : <SaveSummary statuses={statuses} />}
            {submit.error && <Alert variant="destructive"><AlertCircle />{submit.error}</Alert>}
          </CardContent>
          {!locked && !(completed && !canRestart) && (
            <CardFooter>
              {completed ? (
                <Button variant="outline" className="w-full" onClick={onRestart}><RotateCcw />Start a new attempt</Button>
              ) : (
                <Button type="submit" className="w-full" disabled={submit.busy}>
                  {submit.busy && <Loader2 className="animate-spin motion-reduce:animate-none" />}{submit.busy ? 'Submitting…' : reviewing ? 'Submit attempt' : 'Review answers'}
                </Button>
              )}
            </CardFooter>
          )}
        </Card>
        {!locked && <div className="mt-3"><AssistancePanel attemptId={attemptId} api={api.assistance} /></div>}
        <div className="mt-3"><FormReports form={form} canReport={!locked && form.status === 'APPROVED'} api={api.formReports} /></div>
        <div className="mt-3"><PreparationChecklist items={form.checklist} collapsible /></div>
        <p className="mt-3 flex gap-2 px-1 text-xs text-muted-foreground">
          <ShieldCheck className="size-3.5 shrink-0" />Practice copy. Nothing is sent to the real website.
        </p>
      </aside>

      <AlertDialog open={confirmOpen} onOpenChange={setConfirmOpen}>
        <AlertDialogContent>
          <AlertDialogHeader>
            <AlertDialogTitle>Submit with {unanswered} required question{unanswered === 1 ? '' : 's'} unanswered?</AlertDialogTitle>
            <AlertDialogDescription>You will see which answers need attention, but this attempt will be locked. Start a new attempt to try again.</AlertDialogDescription>
          </AlertDialogHeader>
          <AlertDialogFooter>
            <AlertDialogCancel>Keep reviewing</AlertDialogCancel>
            <AlertDialogAction onClick={requestSubmit}>Submit anyway</AlertDialogAction>
          </AlertDialogFooter>
        </AlertDialogContent>
      </AlertDialog>
    </form>
  );
}

function EmptyResume({ message, onRestart }) {
  return (
    <Card className="flex flex-col items-center px-6 py-12 text-center">
      <span className="mb-4 grid size-11 place-items-center rounded-full bg-destructive-soft text-destructive"><AlertCircle className="size-5" /></span>
      <p role="alert" className="text-sm font-medium">{message}</p>
      <Button variant="outline" className="mt-5" onClick={onRestart}>Start a new attempt</Button>
    </Card>
  );
}
