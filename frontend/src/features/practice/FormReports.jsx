// US-24: a learner reports a problem with the form they are practising and
// follows what the Form Reviewer found. Only reviewers change a report's status.
import { Flag } from 'lucide-react';
import { useCallback, useEffect, useState } from 'react';
import { Button } from '@/components/ui/button.jsx';
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/card.jsx';
import { formatDateTime } from '@/lib/format.js';
import * as defaultApi from '../../api/formReports.js';
import { ChangeStatus } from '../instructors/InstructorForms.jsx';
import { ReportDialog } from '../instructors/ReportProblem.jsx';

export default function FormReports({ form, canReport = true, api = {} }) {
  const listMyFormReports = api.listMyFormReports ?? defaultApi.listMyFormReports;
  const createFormReport = api.createFormReport ?? defaultApi.createFormReport;
  const [reports, setReports] = useState([]);
  const [open, setOpen] = useState(false);
  const [sent, setSent] = useState(false);

  const load = useCallback(() => listMyFormReports().then(
    (items) => setReports(items.filter((report) => report.formId === form.id)),
    () => {}, // The list is extra context; reporting still works without it.
  ), [form.id, listMyFormReports]);
  useEffect(() => { load(); }, [load]);

  if (!canReport && !reports.length) return null;
  return (
    <Card className="h-fit">
      <CardHeader>
        <CardTitle>Something wrong with this form?</CardTitle>
        <CardDescription>If a question differs from the real form, tell a Form Reviewer.</CardDescription>
      </CardHeader>
      <CardContent className="space-y-3">
        {canReport && (
          <Button variant="outline" size="sm" onClick={() => { setSent(false); setOpen(true); }}><Flag />Report a problem</Button>
        )}
        {sent && <p role="status" className="text-[13px] font-medium text-success">Report sent. A Form Reviewer’s answer appears here.</p>}
        {reports.length > 0 && (
          <ul aria-label="Your reports" className="space-y-2">
            {reports.map((report) => (
              <li key={report.id} className="space-y-1 rounded-md border px-3 py-2 text-[13px]">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <span className="font-medium">{report.fieldLabel || 'The whole form'}</span>
                  <ChangeStatus status={report.status} />
                </div>
                <p className="whitespace-pre-wrap break-words">{report.description}</p>
                {report.response && <p className="rounded-md bg-muted px-2 py-1.5"><span className="font-medium">{report.resolvedBy ?? 'Form Reviewer'}:</span> {report.response}</p>}
                <p className="text-xs text-muted-foreground">Reported {formatDateTime(report.createdAt)}{report.status !== 'OPEN' && report.updatedAt ? `, updated ${formatDateTime(report.updatedAt)}` : ''}</p>
              </li>
            ))}
          </ul>
        )}
      </CardContent>
      {open && (
        <ReportDialog form={form} open onOpenChange={setOpen} createChangeRequest={createFormReport}
          onSent={() => { setSent(true); load(); }} />
      )}
    </Card>
  );
}
