import { api } from '../api/client';
import type { Article } from './types';

/**
 * The list endpoint returns summaries only. Fetch each published article body
 * from the detail endpoint so the education pages show the full text.
 */
export async function fetchPublishedArticles(category?: string): Promise<Article[]> {
  const response = await api.get<{ articles: Article[] }>('/api/awareness/articles', {
    params: category ? { category } : undefined,
  });
  const summaries = response.data.articles;
  return Promise.all(
    summaries.map(async (article) => {
      if (article.body) return article;
      try {
        const detail = await api.get<{ article: Article }>(
          `/api/awareness/articles/${encodeURIComponent(article.slug)}`,
        );
        return detail.data.article;
      } catch {
        return article;
      }
    }),
  );
}
