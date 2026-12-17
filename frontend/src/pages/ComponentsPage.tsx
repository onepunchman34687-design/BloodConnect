import { useEffect, useState } from 'react';
import { errorMessage } from '../api/client';
import { Alert } from '../components/Alert';
import { EmptyState } from '../components/EmptyState';
import { Layout } from '../components/Layout';
import { PageHeader } from '../components/PageHeader';
import { SectionHeading } from '../components/SectionHeading';
import { Skeleton } from '../components/Skeleton';
import { fetchPublishedArticles } from '../lib/articles';
import { type Article } from '../lib/types';

const COMPONENTS = [
  {
    name: 'Whole blood',
    description: 'Blood as it is collected, with all components present.',
    function: 'Carries oxygen, fights infection and helps clotting.',
    uses: 'May be used when several components are needed at once.',
  },
  {
    name: 'Red blood cells',
    description: 'The cells that carry oxygen around the body.',
    function: 'Transport oxygen from the lungs to tissues.',
    uses: 'Often requested when oxygen-carrying capacity is low.',
  },
  {
    name: 'Platelets',
    description: 'Small cell fragments that help blood clot.',
    function: 'Form clots and stop bleeding.',
    uses: 'May be requested when clotting is impaired.',
  },
  {
    name: 'Plasma',
    description: 'The liquid part of blood.',
    function: 'Carries cells, nutrients and clotting factors.',
    uses: 'May be requested for clotting factors or volume support.',
  },
];

export function ComponentsPage() {
  const [articles, setArticles] = useState<Article[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');

  useEffect(() => {
    let active = true;
    (async () => {
      try {
        const rows = await fetchPublishedArticles('blood_components');
        if (active) setArticles(rows);
      } catch (err) {
        if (active) setError(errorMessage(err));
      } finally {
        if (active) setLoading(false);
      }
    })();
    return () => {
      active = false;
    };
  }, []);

  return (
    <Layout>
      <PageHeader
        eyebrow="Education"
        title="Blood components"
        subtitle="General information about what blood is made of and why hospitals may request different parts."
      />

      <div className="mt-6">
        <Alert tone="warn" title="BloodConnect does not decide treatment or compatibility">
          <p>
            Hospitals and their blood banks decide which component is needed for a patient and
            whether a donor is eligible or compatible. BloodConnect only helps willing donors reach
            verified hospitals.
          </p>
        </Alert>
      </div>

      <section className="mt-6" aria-labelledby="component-types-heading">
        <SectionHeading
          id="component-types-heading"
          title="Blood components"
          description="A simple overview of the main parts of blood and their general roles."
        />
        <div className="mt-4 grid gap-4 sm:grid-cols-2">
          {COMPONENTS.map((component) => (
            <article key={component.name} className="card">
              <div className="card-head">
                <h3 className="text-base font-semibold text-ink-900">{component.name}</h3>
              </div>
              <div className="card-body space-y-2 text-sm text-ink-700">
                <p>{component.description}</p>
                <p>
                  <span className="font-medium text-ink-900">Function:</span> {component.function}
                </p>
                <p>
                  <span className="font-medium text-ink-900">General uses:</span> {component.uses}
                </p>
              </div>
            </article>
          ))}
        </div>
      </section>

      <section className="mt-6 card" aria-labelledby="component-requests-heading">
        <div className="card-head">
          <SectionHeading
            id="component-requests-heading"
            level={3}
            title="Why hospitals request different components"
          />
        </div>
        <div className="card-body text-sm leading-relaxed text-ink-700">
          <p>
            Different treatments need different parts of blood. Hospitals decide which component is
            needed for each patient. BloodConnect only helps willing donors reach verified
            hospitals; it does not decide treatment or compatibility.
          </p>
        </div>
      </section>

      <section className="mt-8" aria-labelledby="component-articles-heading">
        <SectionHeading
          id="component-articles-heading"
          eyebrow="Learn more"
          title="Detailed articles"
          description="Published component articles from this deployment."
        />

        {error ? (
          <div className="mt-4">
            <Alert tone="error" title="Could not load component articles">
              {error}
            </Alert>
          </div>
        ) : null}

        <div className="mt-4 space-y-4">
          {loading ? (
            <Skeleton lines={4} />
          ) : articles.length === 0 ? (
            <EmptyState
              icon="consent"
              title="No detailed article yet"
              hint="An administrator can add one. The general component overview above is still available."
            />
          ) : (
            articles.map((article) => (
              <article key={article.id} className="card">
                <div className="card-head">
                  <h3 className="text-base font-semibold text-ink-900">{article.title}</h3>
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
