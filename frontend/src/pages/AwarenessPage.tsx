import { useEffect, useState } from 'react';
import { api, errorMessage } from '../api/client';
import { EmptyState } from '../components/EmptyState';
import { Layout } from '../components/Layout';
import { PageHeader } from '../components/PageHeader';
import { Skeleton } from '../components/Skeleton';
import { type Article } from '../lib/types';

const CATEGORIES = [
  { key: 'blood_groups', label: 'Blood groups' },
  { key: 'blood_components', label: 'Blood components' },
  { key: 'myths_facts', label: 'Myths and facts' },
  { key: 'donation_process', label: 'Donation process' },
  { key: 'faq', label: 'Frequently asked questions' },
];

export function AwarenessPage() {
  const [articles, setArticles] = useState<Article[]>([]);
  const [active, setActive] = useState('blood_groups');
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');

  useEffect(() => {
    let activeFlag = true;
    (async () => {
      try {
        const response = await api.get<{ articles: Article[] }>('/api/awareness/articles');
        if (activeFlag) setArticles(response.data.articles);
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
        subtitle="Educational information about blood groups, components and donation. Medical decisions belong to qualified professionals."
      />

      {error ? <div className="mt-6"><p className="text-sm text-red-700">{error}</p></div> : null}

      <div className="mt-6 flex flex-wrap gap-2">
        {CATEGORIES.map((category) => (
          <button
            key={category.key}
            type="button"
            className={active === category.key ? 'btn-primary' : 'btn-outline'}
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
            hint="An administrator can add educational content."
          />
        ) : (
          filtered.map((article) => (
            <article key={article.id} className="card">
              <div className="card-head">
                <div>
                  <h2 className="text-base font-semibold text-ink-900">{article.title}</h2>
                  {article.summary ? (
                    <p className="mt-0.5 text-sm text-ink-500">{article.summary}</p>
                  ) : null}
                </div>
              </div>
              <div className="card-body">
                <p className="whitespace-pre-line text-sm leading-relaxed text-ink-700">{article.body}</p>
              </div>
            </article>
          ))
        )}
      </div>
    </Layout>
  );
}
