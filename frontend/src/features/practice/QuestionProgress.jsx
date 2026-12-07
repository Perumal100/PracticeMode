// "Question 6 of 14 · about 5 minutes left" on long forms. The time comes from
// how long a question took in learners' past completed attempts.
import { Progress } from '@/components/ui/progress.jsx';

export const LONG_FORM_QUESTIONS = 6;
// Used until enough attempts have been completed to measure a real pace.
export const DEFAULT_SECONDS_PER_QUESTION = 30;

export function timeLeft(remaining, secondsPerQuestion) {
  if (remaining <= 0) return 'every question answered';
  const seconds = remaining * secondsPerQuestion;
  if (seconds < 60) return 'less than a minute left';
  const minutes = Math.round(seconds / 60);
  return `about ${minutes} minute${minutes === 1 ? '' : 's'} left`;
}

function basis(estimate) {
  if (!estimate) return 'Time is a typical estimate until more learners finish this form.';
  const n = estimate.based_on_attempts;
  return estimate.scope === 'form'
    ? `Time based on ${n} past attempt${n === 1 ? '' : 's'} at this form.`
    : `Time based on ${n} past attempts at other forms.`;
}

// `current` is the 0-based question the learner is on.
export default function QuestionProgress({ total, current, answeredCount, estimate }) {
  const secondsPerQuestion = estimate?.seconds_per_question ?? DEFAULT_SECONDS_PER_QUESTION;
  return (
    <div className="sticky top-[var(--app-header-height,0px)] z-20 rounded-lg border bg-card/95 px-4 py-3 backdrop-blur supports-[backdrop-filter]:bg-card/80">
      <div className="flex flex-wrap items-baseline justify-between gap-x-4 gap-y-1">
        <p className="text-sm font-medium tabular-nums">
          Question {Math.min(current + 1, total)} of {total}
          <span className="font-normal text-muted-foreground"> · {timeLeft(total - answeredCount, secondsPerQuestion)}</span>
        </p>
        <p className="text-xs tabular-nums text-muted-foreground">{answeredCount} of {total} answered</p>
      </div>
      <Progress value={answeredCount} max={total} label="Questions answered" className="mt-2" />
      <p className="mt-1.5 text-xs text-muted-foreground">{basis(estimate)}</p>
    </div>
  );
}
