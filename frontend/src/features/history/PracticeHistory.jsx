// The learner's practice history, kept on their account: every attempt on
// every form, with how far it got and how many answers needed attention.
import { AlertCircle, ArrowRight, History, RefreshCw } from 'lucide-react';
import { useCallback, useEffect, useState } from 'react';
import { EmptyState } from '@/components/empty-state.jsx';
import { PageHeader } from '@/components/page-header.jsx';
import { Alert } from '@/components/ui/alert.jsx';
import { StatusBadge } from '@/components/ui/badge.jsx';
import { Button } from '@/components/ui/button.jsx';
import { Card } from '@/components/ui/card.jsx';
import { Skeleton } from '@/components/ui/skeleton.jsx';
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from '@/components/ui/table.jsx';
import { formatDateTime } from '@/lib/format.js';
import { listMyAttempts as defaultListMyAttempts } from '../../api/attempts.js';

const FORM_NOTE = { SUPERSEDED: 'since updated to a newer version', WITHDRAWN: 'removed by a Form Reviewer' };

function formNote(attempt) {
  const parts = [attempt.formVersion && `Version ${attempt.formVersion}`, FORM_NOTE[attempt.formStatus]].filter(Boolean);
  return parts.length ? parts.join(', ') : null;
}

function Result({ attempt }) {
  if (attempt.status !== 'COMPLETED') return <span className="text-muted-foreground">{attempt.answeredCount} answered so far</span>;
  if (attempt.issueCount === 0) return <span className="text-success">No problems found</span>;
  return <span>{attempt.issueCount} answer{attempt.issueCount === 1 ? '' : 's'} needed attention</span>;
}
function AttemptComparison({ attempts }) {
  const pairs = new Map();

  for (const attempt of attempts) {
    if (attempt.status !== 'COMPLETED' || typeof attempt.isGuided !== 'boolean') {
      continue;
    }

    if (!pairs.has(attempt.formId)) {
      pairs.set(attempt.formId, { title: attempt.formTitle });
    }

    const pair = pairs.get(attempt.formId);
    const mode = attempt.isGuided ? 'guided' : 'independent';
    pair[mode] ??= attempt;
  }

  const comparisons = [...pairs.entries()].filter(
    ([, pair]) => pair.guided && pair.independent,
  );

  return (
    <section className="my-4 space-y-3" aria-labelledby="attempt-comparison-title">
      <h2 id="attempt-comparison-title" className="text-lg font-semibold">
        Compare attempts
      </h2>

      {comparisons.length === 0 && (
        <p className="text-sm text-muted-foreground">
          Complete one guided and one independent attempt on the same form to compare them.
        </p>
      )}

      {comparisons.map(([formId, { title, guided, independent }]) => (
        <Card key={formId} className="p-4">
          <h3 className="mb-3 font-medium">{title}</h3>
          <div className="grid grid-cols-2 gap-4 text-sm">
            {[
              ['Guided', guided],
              ['Independent', independent],
            ].map(([label, attempt]) => (
              <div key={label} className="space-y-1">
                <h4 className="font-semibold">{label}</h4>
                <p>Completed {formatDateTime(attempt.completedAt)}</p>
                <p><Result attempt={attempt} /></p>
                <p>Hints viewed: {attempt.hintViewCount ?? 'Not recorded'}</p>
              </div>
            ))}
          </div>
        </Card>
      ))}
    </section>
  );
}

export default function PracticeHistory({ onOpen, onBrowse, listMyAttempts = defaultListMyAttempts }) {
  const [state, setState] = useState({ status: 'loading', attempts: [] });

  const load = useCallback(() => {
    setState({ status: 'loading', attempts: [] });
    listMyAttempts().then(
      (attempts) => setState({ status: 'ready', attempts }),
      () => setState({ status: 'error', attempts: [] }),
    );
  }, [listMyAttempts]);

  useEffect(() => { load(); }, [load]);

  return (
    <>
      <PageHeader title="My practice" description="Every attempt you have made, kept on your account. Open one to continue it or to see its feedback." />
      {state.status === 'ready' && state.attempts.length > 0 && (
        <AttemptComparison attempts={state.attempts} />
      )}
      {state.status === 'loading' && (
        <Card className="space-y-3 p-4" aria-busy="true">
          {[0, 1, 2].map((i) => <Skeleton key={i} className="h-10" />)}
          <span className="sr-only">Loading your practice history…</span>
        </Card>
      )}
      {state.status === 'error' && (
        <Alert variant="destructive">
          <AlertCircle />
          <div className="flex flex-1 flex-wrap items-center justify-between gap-3">
            Your practice history could not be loaded.
            <Button variant="outline" size="sm" onClick={load}><RefreshCw />Try again</Button>
          </div>
        </Alert>
      )}
      {state.status === 'ready' && state.attempts.length === 0 && (
        <EmptyState role="status" icon={History} title="You have not practised a form yet"
          description="Pick a form from the catalog. Your answers and results will be kept here."
          action={<Button onClick={onBrowse}>Browse practice forms</Button>} />
      )}
      {state.status === 'ready' && state.attempts.length > 0 && (
        <Card>
          <Table>
            <TableHeader>
              <TableRow className="hover:bg-transparent">
                <TableHead>Practice form</TableHead>
                <TableHead>Started</TableHead>
                <TableHead>Attempt</TableHead>
                <TableHead>Result</TableHead>
                <TableHead><span className="sr-only">Open</span></TableHead>
              </TableRow>
            </TableHeader>
            <TableBody>
              {state.attempts.map((attempt) => {
                const open = attempt.status === 'COMPLETED' ? 'View result' : 'Continue';
                return (
                  <TableRow key={attempt.id}>
                    <TableCell>
                      <span className="font-medium">{attempt.formTitle}</span>
                      {formNote(attempt) && <span className="block text-xs text-muted-foreground">{formNote(attempt)}</span>}
                    </TableCell>
                    <TableCell className="whitespace-nowrap tabular-nums">{formatDateTime(attempt.startedAt)}</TableCell>
                    <TableCell><StatusBadge status={attempt.status} /></TableCell>
                    <TableCell><Result attempt={attempt} /></TableCell>
                    <TableCell className="text-right">
                      <Button variant="outline" size="sm" onClick={() => onOpen(attempt)} aria-label={`${open}: ${attempt.formTitle}, started ${formatDateTime(attempt.startedAt)}`}>
                        {open}<ArrowRight />
                      </Button>
                    </TableCell>
                  </TableRow>
                );
              })}
            </TableBody>
          </Table>
        </Card>
      )}
    </>
  );
}
