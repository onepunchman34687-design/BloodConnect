import { Spinner } from './Spinner';

export function LoadingScreen({ label = 'Loading…' }: { label?: string }) {
  return (
    <div className="flex min-h-[55vh] flex-col items-center justify-center gap-4" role="status">
      <Spinner size="lg" />
      <p className="text-sm font-medium text-ink-500">{label}</p>
    </div>
  );
}
