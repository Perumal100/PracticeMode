// Import a PDF form. Government forms are usually PDFs rather than web pages:
// the questions are read from the PDF's fillable fields (or its layout), and
// the form then waits in the review queue like an extension import.
import { AlertCircle, ArrowRight, CheckCircle2, CircleAlert, FileUp, Loader2, ShieldCheck } from 'lucide-react';
import { useState } from 'react';
import { PageHeader } from '@/components/page-header.jsx';
import { Alert, AlertDescription, AlertTitle } from '@/components/ui/alert.jsx';
import { Button } from '@/components/ui/button.jsx';
import { Card, CardContent, CardDescription, CardFooter, CardHeader, CardTitle } from '@/components/ui/card.jsx';
import { Input, Label } from '@/components/ui/input.jsx';
import { importPdfForm as defaultImport } from '../../api/review.js';

const MAX_BYTES = 4 * 1024 * 1024;
const METHOD = {
  fillable: 'from its fillable fields',
  layout: 'from the page layout, because the PDF has no fillable fields. Check every question carefully',
};

function looksLikeLink(value) {
  try {
    const url = new URL(value);
    return url.protocol === 'https:' || url.protocol === 'http:';
  } catch {
    return false;
  }
}

export function ImportReport({ form, onOpen }) {
  const report = form.import_report;
  const fromPage = report.labelSources?.nearby ?? 0;
  return (
    <Card>
      <CardHeader>
        <CardTitle className="flex items-center gap-2"><CheckCircle2 className="size-5 text-success" />{form.title} is ready for review</CardTitle>
        <CardDescription>
          {report.questions} question{report.questions === 1 ? '' : 's'} read from {report.pages} page{report.pages === 1 ? '' : 's'}, {METHOD[report.method] ?? ''}.
        </CardDescription>
      </CardHeader>
      <CardContent className="space-y-3 text-sm">
        <ul className="list-disc space-y-1 pl-5 text-muted-foreground">
          {report.xfa && <li>Labels were taken from the form&rsquo;s printed captions.</li>}
          {fromPage > 0 && <li>{fromPage} label{fromPage === 1 ? ' was' : 's were'} taken from the text printed next to the field.</li>}
          {report.skippedCount > 0 && (
            <li>
              {report.skippedCount} field{report.skippedCount === 1 ? ' was' : 's were'} left out
              {report.skipped?.length ? ` (${[...new Set(report.skipped.map((s) => s.reason))].join(', ')})` : ''}.
            </li>
          )}
        </ul>
        {report.unlabelled > 0 && (
          <Alert variant="warning">
            <CircleAlert />
            {report.unlabelled} question{report.unlabelled === 1 ? ' has' : 's have'} no label in the PDF and {report.unlabelled === 1 ? 'is' : 'are'} called &ldquo;Question N&rdquo;. Rename {report.unlabelled === 1 ? 'it' : 'them'} before approving.
          </Alert>
        )}
        <p className="text-muted-foreground">Compare the questions with the PDF before approving. Learners only see the form once it is approved.</p>
      </CardContent>
      <CardFooter>
        <Button onClick={() => onOpen(form.id)}>Open in review<ArrowRight /></Button>
      </CardFooter>
    </Card>
  );
}

export default function ImportPdf({ onOpen, api = {} }) {
  const importPdfForm = api.importPdfForm ?? defaultImport;
  const [file, setFile] = useState(null);
  const [sourceUrl, setSourceUrl] = useState('');
  const [title, setTitle] = useState('');
  const [categories, setCategories] = useState('');
  const [state, setState] = useState({ busy: false, error: null, form: null });

  const fileProblem = file && (file.size > MAX_BYTES ? 'This PDF is larger than 4 MB.' : !/\.pdf$/i.test(file.name) && file.type !== 'application/pdf' ? 'Choose a PDF file.' : null);
  const linkProblem = sourceUrl && !looksLikeLink(sourceUrl) ? 'Enter a full link, starting with https://' : null;
  const ready = file && !fileProblem && looksLikeLink(sourceUrl) && !state.busy;

  async function submit(event) {
    event.preventDefault();
    if (!ready) return;
    setState({ busy: true, error: null, form: null });
    try {
      const form = await importPdfForm({ file, sourceUrl: sourceUrl.trim(), title: title.trim(), categories: categories.trim() });
      setState({ busy: false, error: null, form });
    } catch (error) {
      setState({ busy: false, error: error?.message ?? 'The PDF could not be imported. Please try again.', form: null });
    }
  }

  function reset() {
    setFile(null);
    setSourceUrl('');
    setTitle('');
    setCategories('');
    setState({ busy: false, error: null, form: null });
  }

  return (
    <>
      <PageHeader
        title="Import a PDF form"
        description="Government forms are usually PDFs rather than web pages. Upload the blank form: its questions are read from the PDF and wait in the review queue for you to check."
      />
      <div className="grid gap-6 lg:grid-cols-[minmax(0,1fr)_320px]">
        {state.form ? (
          <div className="space-y-3">
            <ImportReport form={state.form} onOpen={onOpen} />
            <Button variant="outline" onClick={reset}>Import another PDF</Button>
          </div>
        ) : (
          <Card>
            <form onSubmit={submit} noValidate>
              <CardContent className="space-y-5 pt-5">
                <div className="space-y-1.5">
                  <Label htmlFor="pdf-file">PDF form</Label>
                  <Input id="pdf-file" type="file" accept="application/pdf,.pdf" aria-invalid={Boolean(fileProblem)} aria-describedby="pdf-file-help"
                    onChange={(e) => setFile(e.target.files?.[0] ?? null)} className="h-auto py-2 file:mr-3 file:rounded file:border-0 file:bg-muted file:px-2.5 file:py-1 file:text-sm file:font-medium" />
                  <p id="pdf-file-help" className={fileProblem ? 'text-[13px] text-destructive' : 'text-[13px] text-muted-foreground'}>
                    {fileProblem ?? 'Up to 4 MB. A fillable PDF (one you can type into) gives the best result.'}
                  </p>
                </div>
                <div className="space-y-1.5">
                  <Label htmlFor="pdf-source">Link to the official form</Label>
                  <Input id="pdf-source" type="url" inputMode="url" placeholder="https://www.agency.gov/forms/form.pdf" value={sourceUrl}
                    aria-invalid={Boolean(linkProblem)} aria-describedby="pdf-source-help" onChange={(e) => setSourceUrl(e.target.value)} />
                  <p id="pdf-source-help" className={linkProblem ? 'text-[13px] text-destructive' : 'text-[13px] text-muted-foreground'}>
                    {linkProblem ?? 'Where the form is published, so reviewers can compare the practice copy with it.'}
                  </p>
                </div>
                <div className="grid gap-5 sm:grid-cols-2">
                  <div className="space-y-1.5">
                    <Label htmlFor="pdf-title">Title <span className="font-normal text-muted-foreground">(optional)</span></Label>
                    <Input id="pdf-title" value={title} maxLength={200} placeholder="Taken from the PDF if empty" onChange={(e) => setTitle(e.target.value)} />
                  </div>
                  <div className="space-y-1.5">
                    <Label htmlFor="pdf-categories">Categories <span className="font-normal text-muted-foreground">(optional)</span></Label>
                    <Input id="pdf-categories" value={categories} maxLength={500} placeholder="Benefits, Government" onChange={(e) => setCategories(e.target.value)} />
                  </div>
                </div>
                {state.error && <Alert variant="destructive"><AlertCircle />{state.error}</Alert>}
              </CardContent>
              <CardFooter>
                <Button type="submit" disabled={!ready}>
                  {state.busy ? <Loader2 className="animate-spin motion-reduce:animate-none" /> : <FileUp />}
                  {state.busy ? 'Reading the PDF…' : 'Import PDF'}
                </Button>
              </CardFooter>
            </form>
          </Card>
        )}
        <aside className="space-y-3">
          <Alert variant="info">
            <ShieldCheck />
            <div>
              <AlertTitle>Upload the blank form only</AlertTitle>
              <AlertDescription>Never upload a copy filled in with someone&rsquo;s real details. Only the questions are kept.</AlertDescription>
            </div>
          </Alert>
          <Card>
            <CardHeader><CardTitle className="text-sm">How questions are found</CardTitle></CardHeader>
            <CardContent>
              <ol className="list-decimal space-y-1.5 pl-5 text-[13px] text-muted-foreground">
                <li><span className="font-medium text-foreground">Fillable PDFs:</span> each field keeps its type, choices, length limit and &ldquo;required&rdquo; flag.</li>
                <li><span className="font-medium text-foreground">Printed forms:</span> blanks, boxes and &ldquo;Label:&rdquo; lines are read from the page. Check these closely.</li>
                <li><span className="font-medium text-foreground">Scanned images</span> cannot be read. Look for a fillable version on the agency&rsquo;s website.</li>
              </ol>
            </CardContent>
          </Card>
        </aside>
      </div>
    </>
  );
}
