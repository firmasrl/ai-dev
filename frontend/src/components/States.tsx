import { errorMessage } from '../lib/errors';

export function LoadingState({ label = 'Loading…' }: { label?: string }) {
  return (
    <p className="state" role="status">
      {label}
    </p>
  );
}

export function ErrorState({ error, onRetry }: { error: unknown; onRetry?: () => void }) {
  return (
    <div className="state" role="alert">
      <p>
        <span aria-hidden="true">⚠ </span>
        {errorMessage(error)}
      </p>
      {onRetry && (
        <button type="button" className="btn" onClick={onRetry}>
          Try again
        </button>
      )}
    </div>
  );
}

/** A form-level error from the API, read out when it appears. */
export function FormError({ error }: { error: unknown }) {
  if (!error) {
    return null;
  }
  return (
    <p className="form-error" role="alert">
      <span aria-hidden="true">⚠ </span>
      {errorMessage(error)}
    </p>
  );
}

/** The error under one field; `id` is what the input's aria-describedby points at. */
export function FieldError({ id, message }: { id: string; message: string | null | undefined }) {
  if (!message) {
    return null;
  }
  return (
    <p id={id} className="field-error">
      <span aria-hidden="true">⚠ </span>
      {message}
    </p>
  );
}
