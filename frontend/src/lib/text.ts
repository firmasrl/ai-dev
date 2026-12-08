/**
 * Length of a text as the back end counts it.
 *
 * JavaScript's `.length` counts UTF-16 units, so "💪" is 2; Python's `len()`
 * counts code points, so it is 1. The 280-character message limit and the
 * 80-character title limit are checked in Python, so count the same way here,
 * or an emoji-heavy message would be refused by the app but fit the API.
 */
export function textLength(text: string): number {
  return [...text].length;
}
