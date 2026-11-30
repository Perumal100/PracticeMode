// US-21: favourite practice forms. The API is a test double.
import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import { afterEach, describe, expect, it, vi } from 'vitest';
import Catalog from '../../catalog/Catalog.jsx';
import Favorites from '../Favorites.jsx';

const forms = [
  { id: 'f1', title: 'Housing application', status: 'APPROVED', categories: ['Housing'] },
  { id: 'f2', title: 'Job application', status: 'APPROVED', categories: ['Employment'] },
];

afterEach(() => vi.restoreAllMocks());

function renderCatalog(overrides = {}) {
  const props = {
    onOpen: () => {},
    listForms: vi.fn().mockResolvedValue(forms),
    listMyAttempts: vi.fn().mockResolvedValue([]),
    listFavorites: vi.fn().mockResolvedValue([forms[0]]),
    addFavorite: vi.fn().mockResolvedValue({ formId: 'f2', favorite: true }),
    removeFavorite: vi.fn().mockResolvedValue(null),
    ...overrides,
  };
  render(<Catalog {...props} />);
  return props;
}

describe('Catalog favourites', () => {
  it('marks forms already in the learner\'s favourites', async () => {
    renderCatalog();
    expect(await screen.findByRole('button', { name: 'Remove from favourites: Housing application' })).toHaveAttribute('aria-pressed', 'true');
    expect(screen.getByRole('button', { name: 'Add to favourites: Job application' })).toHaveAttribute('aria-pressed', 'false');
  });

  it('adds and removes a favourite', async () => {
    const props = renderCatalog();
    fireEvent.click(await screen.findByRole('button', { name: 'Add to favourites: Job application' }));
    expect(props.addFavorite).toHaveBeenCalledWith('f2');
    expect(await screen.findByRole('button', { name: 'Remove from favourites: Job application' })).toBeInTheDocument();
    fireEvent.click(screen.getByRole('button', { name: 'Remove from favourites: Housing application' }));
    expect(props.removeFavorite).toHaveBeenCalledWith('f1');
    expect(await screen.findByRole('button', { name: 'Add to favourites: Housing application' })).toBeInTheDocument();
  });

  it('keeps the star unchanged when saving fails', async () => {
    renderCatalog({ addFavorite: vi.fn().mockRejectedValue(new Error('down')) });
    fireEvent.click(await screen.findByRole('button', { name: 'Add to favourites: Job application' }));
    await waitFor(() => expect(screen.getByRole('button', { name: 'Add to favourites: Job application' })).not.toBeDisabled());
  });

  it('still lists forms without stars when favourites cannot be loaded', async () => {
    renderCatalog({ listFavorites: vi.fn().mockRejectedValue(new Error('down')) });
    expect(await screen.findByText('Housing application')).toBeInTheDocument();
    expect(screen.queryByRole('button', { name: /favourites/ })).not.toBeInTheDocument();
  });
});

describe('Favorites page', () => {
  it('lists the learner\'s favourites and opens one', async () => {
    const onOpen = vi.fn();
    render(<Favorites onOpen={onOpen} listFavorites={vi.fn().mockResolvedValue(forms)} removeFavorite={vi.fn()} />);
    fireEvent.click(await screen.findByRole('button', { name: 'Open: Job application' }));
    expect(onOpen).toHaveBeenCalledWith('f2');
  });

  it('removes a favourite from the list', async () => {
    const remove = vi.fn().mockResolvedValue(null);
    render(<Favorites onOpen={() => {}} listFavorites={vi.fn().mockResolvedValue(forms)} removeFavorite={remove} />);
    fireEvent.click(await screen.findByRole('button', { name: 'Remove from favourites: Housing application' }));
    expect(remove).toHaveBeenCalledWith('f1');
    await waitFor(() => expect(screen.queryByText('Housing application')).not.toBeInTheDocument());
    expect(screen.getByText('Job application')).toBeInTheDocument();
  });

  it('explains an empty list', async () => {
    const onBrowse = vi.fn();
    render(<Favorites onOpen={() => {}} onBrowse={onBrowse} listFavorites={vi.fn().mockResolvedValue([])} />);
    expect(await screen.findByText('No favourites yet')).toBeInTheDocument();
    fireEvent.click(screen.getByRole('button', { name: 'Browse practice forms' }));
    expect(onBrowse).toHaveBeenCalled();
  });

  it('offers a retry when the list cannot be loaded', async () => {
    const list = vi.fn().mockRejectedValueOnce(new Error('down')).mockResolvedValueOnce(forms);
    render(<Favorites onOpen={() => {}} listFavorites={list} />);
    fireEvent.click(await screen.findByRole('button', { name: 'Try again' }));
    expect(await screen.findByText('Housing application')).toBeInTheDocument();
  });
});
