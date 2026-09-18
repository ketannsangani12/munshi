/** Shape returned by every backend error response (see apps/common/exceptions.py). */
export interface ApiErrorBody {
  error: {
    code: string;
    message: string;
    details: Record<string, string[]> | null;
  };
}

/** Shape returned by Django REST Framework's PageNumberPagination. */
export interface PaginatedResponse<T> {
  count: number;
  next: string | null;
  previous: string | null;
  results: T[];
}
