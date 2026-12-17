export function SectionHeading({
  id,
  eyebrow,
  title,
  description,
  level = 2,
}: {
  id?: string;
  eyebrow?: string;
  title: string;
  description?: string;
  level?: 2 | 3;
}) {
  const Tag = level === 3 ? 'h3' : 'h2';
  return (
    <div className="flex flex-wrap items-end justify-between gap-3">
      <div className="min-w-0">
        {eyebrow ? <p className="eyebrow">{eyebrow}</p> : null}
        <Tag
          id={id}
          className={
            level === 3
              ? 'mt-1 text-base font-semibold text-ink-900'
              : 'mt-1 text-lg font-semibold text-ink-900 sm:text-xl'
          }
        >
          {title}
        </Tag>
        {description ? (
          <p className="mt-1 max-w-2xl text-sm leading-relaxed text-ink-500">{description}</p>
        ) : null}
      </div>
    </div>
  );
}
