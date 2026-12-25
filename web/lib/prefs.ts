/** Choices kept in this browser. Storage can be missing or blocked: then they last for the visit. */

export const MODEL_PICK = 'assistant.model';

export function readPref(name: string): string {
  try {
    return window.localStorage.getItem(`eulerlab.${name}`) ?? '';
  } catch {
    return '';
  }
}

export function writePref(name: string, value: string): void {
  const key = `eulerlab.${name}`;
  try {
    if (value) window.localStorage.setItem(key, value);
    else window.localStorage.removeItem(key);
  } catch {
    /* not remembered */
  }
  // Other windows hear of it by themselves; this one has to be told.
  window.dispatchEvent(new StorageEvent('storage', { key }));
}
