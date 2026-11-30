// US-21: star toggle that adds a form to, or removes it from, the learner's favourites.
import { Star } from 'lucide-react';
import { Button } from '@/components/ui/button.jsx';
import { cn } from '@/lib/utils';

export function FavoriteButton({ title, favorite, busy = false, onToggle }) {
  return (
    <Button
      variant="ghost"
      size="icon"
      aria-pressed={favorite}
      aria-label={`${favorite ? 'Remove from favourites' : 'Add to favourites'}: ${title}`}
      disabled={busy}
      onClick={onToggle}
    >
      <Star className={cn('size-4', favorite ? 'fill-amber-400 text-amber-500' : 'text-muted-foreground')} />
    </Button>
  );
}
