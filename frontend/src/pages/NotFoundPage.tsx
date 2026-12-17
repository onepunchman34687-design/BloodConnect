import { Link } from 'react-router-dom';
import { Layout } from '../components/Layout';

export function NotFoundPage() {
  return (
    <Layout>
      <div className="mx-auto max-w-lg">
        <div className="card">
          <div className="card-body py-10 text-center">
            <p className="eyebrow">Error 404</p>
            <h1 className="mt-2 text-2xl font-semibold text-ink-900">Page not found</h1>
            <p className="mt-2 text-sm leading-relaxed text-ink-500">
              The page you asked for does not exist or has moved.
            </p>
            <Link className="btn-primary mt-6 inline-flex" to="/">
              Go to my home page
            </Link>
          </div>
        </div>
      </div>
    </Layout>
  );
}
