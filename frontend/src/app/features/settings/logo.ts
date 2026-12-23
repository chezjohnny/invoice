import { Observable } from 'rxjs';

/** What the API takes, as it checks again (app/services/logo.py). */
export const LOGO_TYPES = ['image/png', 'image/jpeg', 'image/webp'];
export const LOGO_MAX_BYTES = 2 * 1024 * 1024;

/** Why a file cannot be the logo, told before sending it; null when it can. */
export function logoProblem(file: Blob): 'type' | 'size' | null {
  if (!LOGO_TYPES.includes(file.type)) return 'type';
  return file.size > LOGO_MAX_BYTES ? 'size' : null;
}

/** An image as a data: URL, for an <img> to show it without an object URL to revoke. */
export function dataUrlOf(blob: Blob): Observable<string> {
  return new Observable((subscriber) => {
    const reader = new FileReader();
    reader.onload = () => {
      subscriber.next(reader.result as string);
      subscriber.complete();
    };
    reader.onerror = () => subscriber.error(reader.error);
    reader.readAsDataURL(blob);
    return () => reader.abort();
  });
}
