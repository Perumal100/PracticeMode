// US-14: every answer on one page before submitting, the way real forms end
// with a "check your answers" step. Problems come from the same rules the
// server applies on submission; "Edit" goes back to that question.
import { AlertCircle, CheckCircle2, CircleAlert, Loader2, Pencil } from 'lucide-react';
import { Alert, AlertTitle } from '@/components/ui/alert.jsx';
import { Button } from '@/components/ui/button.jsx';
import { Card, CardDescription, CardFooter, CardHeader, CardTitle } from '@/components/ui/card.jsx';
import { cn } from '@/lib/utils';
import { guidanceFor } from './guidance.js';
import { messagesByField } from './Question.jsx';

const NOT_SAVED = 'This answer is not saved. Edit it and retry the save before submitting.';
const REQUIRED = 'This field is required.';

const isEmpty = (value) => value === null || value === undefined || (typeof value === 'string' && !value.trim());

// What the learner entered, as text; null when nothing was entered (never made up).
export function answerText(field, value) {
  if (field.input_type === 'checkbox') return value === true ? 'Ticked' : null;
  return isEmpty(value) ? null : String(value);
}

// Problems per field: the server's check, plus answers that never saved. When
// the check could not run, required answers are still checked here.
export function reviewProblems(fields, values, statuses, check) {
  const problems = check.status === 'ready' ? messagesByField(check.feedback) : {};
  for (const field of fields) {
    const list = problems[field.id] ?? [];
    if (check.status === 'error' && field.required && answerText(field, values[field.id]) === null) list.push(REQUIRED);
    if (statuses[field.id]?.state === 'error') list.push(NOT_SAVED);
    if (list.length) problems[field.id] = list;
  }
  return problems;
}

export default function ReviewAnswers({ fields, values, statuses = {}, check, language, onEdit, onBack }) {
  const problems = reviewProblems(fields, values, statuses, check);
  const count = Object.keys(problems).length;
  const checking = check.status === 'loading';

  return (
    <Card>
      <CardHeader>
        <CardTitle>Review your answers</CardTitle>
        <CardDescription>Real forms usually end with this step. Check each answer, then submit. Nothing is submitted until you press Submit attempt.</CardDescription>
      </CardHeader>
      <div className="space-y-2 px-5 pb-4" role="status">
        {checking && <p className="flex items-center gap-2 text-sm text-muted-foreground"><Loader2 className="size-4 animate-spin motion-reduce:animate-none" />Checking your answers…</p>}
        {!checking && count > 0 && (
          <Alert variant="warning"><CircleAlert /><AlertTitle>{count} answer{count === 1 ? ' needs' : 's need'} attention before you submit.</AlertTitle></Alert>
        )}
        {!checking && count === 0 && (
          <Alert variant="success"><CheckCircle2 /><AlertTitle>No problems found. You can submit, or edit any answer first.</AlertTitle></Alert>
        )}
        {check.status === 'error' && (
          <p className="text-[13px] text-muted-foreground">Formats could not be checked just now. They will be checked when you submit.</p>
        )}
      </div>
      <ol className="divide-y border-t" aria-label="Your answers">
        {fields.map((field, index) => {
          const text = answerText(field, values[field.id]);
          const fieldProblems = checking ? [] : problems[field.id] ?? [];
          const translatedLabel = guidanceFor(field, language?.code).translatedLabel;
          return (
            <li key={field.id} className={cn('flex gap-3 px-5 py-3', fieldProblems.length && 'bg-destructive-soft/40')}>
              <span aria-hidden className="w-5 shrink-0 pt-px text-xs leading-5 tabular-nums text-muted-foreground">{index + 1}.</span>
              <div className="min-w-0 flex-1 space-y-1">
                <p className="text-sm font-medium leading-5">
                  {field.label}
                  {field.required && <span className="text-destructive"> *<span className="sr-only"> (required)</span></span>}
                  {translatedLabel && <span lang={language.code} dir="auto" className="block text-[13px] font-normal text-muted-foreground">{translatedLabel}</span>}
                </p>
                {text === null
                  ? <p className="text-sm italic text-muted-foreground">{field.input_type === 'checkbox' ? 'Not ticked' : 'Not answered'}</p>
                  : <p className="whitespace-pre-wrap break-words text-sm">{text}</p>}
                {fieldProblems.length > 0 && (
                  <ul className="space-y-0.5 text-[13px] font-medium text-destructive">
                    {fieldProblems.map((message) => <li key={message} className="flex items-center gap-1.5"><AlertCircle className="size-3.5 shrink-0" />{message}</li>)}
                  </ul>
                )}
              </div>
              <Button type="button" variant="ghost" size="sm" className="shrink-0" onClick={() => onEdit(field.id)} aria-label={`Edit: ${field.label}`}>
                <Pencil />Edit
              </Button>
            </li>
          );
        })}
      </ol>
      <CardFooter className="border-t pt-4">
        <Button type="button" variant="outline" onClick={onBack}>Back to questions</Button>
      </CardFooter>
    </Card>
  );
}
