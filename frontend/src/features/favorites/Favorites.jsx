// US-21: the learner's own favourite practice forms, saved on their account.
import { AlertCircle, ArrowRight, FileText, Star } from 'lucide-react';
import { useCallback, useEffect, useState } from 'react';
import { toast } from 'sonner';
import { EmptyState } from '@/components/empty-state.jsx';
import { PageHeader } from '@/components/page-header.jsx';
import { Alert } from '@/components/ui/alert.jsx';
import { Badge } from '@/components/ui/badge.jsx';
import { Button } from '@/components/ui/button.jsx';
import { Card } from '@/components/ui/card.jsx';
import { Skeleton } from '@/components/ui/skeleton.jsx';
import { listFavorites as defaultListFavorites, removeFavorite as defaultRemoveFavorite } from '../../api/favorites.js';
import { FavoriteButton } from './FavoriteButton.jsx';

export default function Favorites({ onOpen, onBrowse, listFavorites = defaultListFavorites, removeFavorite = defaultRemoveFavorite }) {
  const [state, setState] = useState({ status: 'loading', forms: [] });
  const [busy, setBusy] = useState(null);

  const load = useCallback(() => {
    setState({ status: 'loading', forms: [] });
    listFavorites().then(
      (forms) => setState({ status: 'ready', forms }),
      () => setState({ status: 'error', forms: [] }),
    );
  }, [listFavorites]);

  useEffect(() => { load(); }, [load]);

  async function remove(form) {
    setBusy(form.id);
    try {
      await removeFavorite(form.id);
      setState((s) => ({ ...s, forms: s.forms.filter((f) => f.id !== form.id) }));
    } catch {
      toast.error(`"${form.title}" could not be removed from your favourites. Please try again.`);
    } finally {
      setBusy(null);
    }
  }

  return (
    <>
      <PageHeader title="Favourites" description="Forms you starred in the catalog. Only you can see this list." />
      {state.status === 'loading' && (
        <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
          {[0, 1, 2].map((i) => <Skeleton key={i} className="h-40 rounded-lg" />)}
        </div>
      )}
      {state.status === 'error' && (
        <Alert variant="destructive"><AlertCircle />Your favourites could not be loaded. <Button variant="link" onClick={load}>Try again</Button></Alert>
      )}
      {state.status === 'ready' && state.forms.length === 0 && (
        <EmptyState
          role="status"
          icon={Star}
          title="No favourites yet"
          description="Star a form in the catalog to keep it here."
          action={onBrowse && <Button variant="outline" onClick={onBrowse}>Browse practice forms</Button>}
        />
      )}
      {state.status === 'ready' && state.forms.length > 0 && (
        <ul className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
          {state.forms.map((form) => (
            <li key={form.id}>
              <Card className="flex h-full flex-col p-5">
                <div className="flex items-start justify-between gap-3">
                  <span className="grid size-9 place-items-center rounded-md bg-muted text-muted-foreground"><FileText className="size-4" /></span>
                  <FavoriteButton title={form.title} favorite busy={busy === form.id} onToggle={() => remove(form)} />
                </div>
                <h3 className="mt-4 font-semibold leading-snug">{form.title}</h3>
                <div className="mt-2 flex flex-wrap gap-1.5">
                  {(form.categories ?? []).map((c) => <Badge key={c} variant="secondary">{c}</Badge>)}
                </div>
                <div className="mt-auto pt-5">
                  <Button size="sm" className="w-full" onClick={() => onOpen(form.id)} aria-label={`Open: ${form.title}`}>Open<ArrowRight /></Button>
                </div>
              </Card>
            </li>
          ))}
        </ul>
      )}
    </>
  );
}
