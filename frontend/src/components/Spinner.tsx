/** One spinner for buttons and for full-page loading states. */
const SIZES = {
  sm: 'h-4 w-4 border-2',
  lg: 'h-9 w-9 border-[3px]',
};

export function Spinner({
  variant = 'brand',
  size = 'sm',
}: {
  /** brand: on light backgrounds. light: on the crimson button. */
  variant?: 'brand' | 'light';
  size?: keyof typeof SIZES;
}) {
  const colour =
    variant === 'light' ? 'border-white/40 border-t-white' : 'border-brand-100 border-t-brand-700';
  return (
    <span
      className={`inline-block animate-spin rounded-full ${SIZES[size]} ${colour}`}
      aria-hidden="true"
    />
  );
}
