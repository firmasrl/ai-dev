import { ApiError } from '../api/client';

/** The sentence to show for an error: the API's `detail`, or a general one. */
export function errorMessage(error: unknown): string {
  if (error instanceof ApiError) {
    return error.message;
  }
  return 'Something went wrong. Please try again.';
}
