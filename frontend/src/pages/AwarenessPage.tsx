import { useEffect, useState } from 'react';
import { errorMessage } from '../api/client';
import { Alert } from '../components/Alert';
import { EmptyState } from '../components/EmptyState';
import { Layout } from '../components/Layout';
import { PageHeader } from '../components/PageHeader';
import { ProcessSteps } from '../components/ProcessSteps';
import { SectionHeading } from '../components/SectionHeading';
import { Skeleton } from '../components/Skeleton';
import {
  AWARENESS_BOUNDARIES,
  DONOR_STEPS,
  HOSPITAL_STEPS,
  VISIT_EXPECTATIONS,
  VISIT_PREPARATION,
} from '../content/awareness';
import { fetchPublishedArticles } from '../lib/articles';
import { type Article } from '../lib/types';

const CATEGORIES = [
  { key: 'blood_groups', label: 'Blood groups' },
  { key: 'blood_components', label: 'Blood components' },
  { key: 'myths_facts', label: 'Myths and facts' },
  { key: 'donation_process', label: 'Donation process' },
  { key: 'faq', label: 'Frequently asked questions' },
];

function BulletList({ items }: { items: string[] }) {
  return (
    <ul className="space-y-2 text-sm leading-relaxed text-ink-700">
      {items.map((item) => (
        <li key={item} className="flex gap-2">
          <span
            className="mt-2 h-1.5 w-1.5 shrink-0 rounded-full bg-brand-500"
            aria-hidden="true"
          />
          <span>{item}</span>
        </li>
      ))}
    </ul>
  );
}

export function AwarenessPage() {
  const [articles, setArticles] = useState<Article[]>([]);
  const [active, setActive] = useState('blood_groups');
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');

  useEffect(() => {
    let activeFlag = true;
    (async () => {
      try {
        const rows = await fetchPublishedArticles();
        if (activeFlag) setArticles(rows);
      } catch (err) {
        if (activeFlag) setError(errorMessage(err));
      } finally {
        if (activeFlag) setLoading(false);
      }
    })();
    return () => {
      activeFlag = false;
    };
  }, []);

  const filtered = articles.filter((article) => article.category === active);

  return (
    <Layout>
      <PageHeader
        eyebrow="Awareness"
        title="Blood donation awareness centre"
        subtitle="General, non-medical information about voluntary donation and how BloodConnect works. Medical decisions belong to licensed blood-bank professionals."
      />

      <div className="mt-6 space-y-4">
        <Alert tone="info" title="What BloodConnect does">
          <p>
            BloodConnect connects willing donors with verified hospitals that are requesting donor
            mobilisation. It is not a blood inventory system, medical eligibility checker or
            replacement for a licensed blood bank.
          </p>
        </Alert>

        <section aria-labelledby="how-it-works-heading" className="space-y-3">
          <SectionHeading
            id="how-it-works-heading"
            title="How it works"
            description="A simple path for donors and hospitals. Automatic matching is disabled by default in this project, and demo matching rules are not medically approved."
          />
          <div className="grid gap-4 lg:grid-cols-2">
            <div className="card">
              <div className="card-head">
                <SectionHeading level={3} title="For donors" />
              </div>
              <div className="card-body">
                <ProcessSteps steps={DONOR_STEPS} label="How BloodConnect works for donors" />
              </div>
            </div>
            <div className="card">
              <div className="card-head">
                <SectionHeading level={3} title="For hospitals" />
              </div>
              <div className="card-body">
                <ProcessSteps steps={HOSPITAL_STEPS} label="How BloodConnect works for hospitals" />
              </div>
            </div>
          </div>
        </section>

        <section className="grid gap-4 lg:grid-cols-2">
          <div className="card">
            <div className="card-head">
              <SectionHeading
                level={3}
                title="Preparing for a donation visit"
                description="General preparation only. Follow the hospital blood bank’s instructions."
              />
            </div>
            <div className="card-body">
              <BulletList items={VISIT_PREPARATION} />
            </div>
          </div>
          <div className="card">
            <div className="card-head">
              <SectionHeading
                level={3}
                title="What to expect at the hospital"
                description="The hospital blood bank controls the visit and screening process."
              />
            </div>
            <div className="card-body">
              <BulletList items={VISIT_EXPECTATIONS} />
            </div>
          </div>
        </section>

        <Alert tone="warn" title="Medical decisions stay with licensed blood-bank professionals">
          <ul className="space-y-1">
            {AWARENESS_BOUNDARIES.slice(0, 4).map((item) => (
              <li key={item}>{item}</li>
            ))}
          </ul>
        </Alert>

        <Alert tone="info" title="Your choice and no guarantee">
          <p>{AWARENESS_BOUNDARIES[4]}</p>
          <p className="mt-1">
            BloodConnect does not confirm that a donation will happen. The hospital blood bank
            decides after screening.
          </p>
        </Alert>
      </div>

      <section className="mt-8" aria-labelledby="learn-more-heading">
        <SectionHeading
          id="learn-more-heading"
          eyebrow="Learn more"
          title="Awareness articles"
          description="Published educational articles from this deployment. No article replaces advice from a licensed blood bank."
        />

        {error ? (
          <div className="mt-4">
            <Alert tone="error" title="Could not load awareness articles">
              {error}
            </Alert>
          </div>
        ) : null}

        <div
          className="mt-4 flex flex-wrap gap-2"
          role="group"
          aria-label="Awareness article categories"
        >
          {CATEGORIES.map((category) => (
            <button
              key={category.key}
              type="button"
              className={active === category.key ? 'btn-primary' : 'btn-outline'}
              aria-pressed={active === category.key}
              onClick={() => setActive(category.key)}
            >
              {category.label}
            </button>
          ))}
        </div>

        <div className="mt-6 space-y-4">
          {loading ? (
            <Skeleton lines={6} />
          ) : filtered.length === 0 ? (
            <EmptyState
              icon="consent"
              title="No articles in this section yet"
              hint="An administrator can add educational content. General guidance above is still available."
            />
          ) : (
            filtered.map((article) => (
              <article key={article.id} className="card">
                <div className="card-head">
                  <div>
                    <h3 className="text-base font-semibold text-ink-900">{article.title}</h3>
                    {article.summary ? (
                      <p className="mt-0.5 text-sm text-ink-500">{article.summary}</p>
                    ) : null}
                  </div>
                </div>
                {article.body ? (
                  <div className="card-body">
                    <p className="whitespace-pre-line text-sm leading-relaxed text-ink-700">
                      {article.body}
                    </p>
                  </div>
                ) : null}
              </article>
            ))
          )}
        </div>
      </section>
    </Layout>
  );
}
