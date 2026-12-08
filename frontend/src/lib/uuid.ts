/**
 * A random version 4 UUID.
 *
 * `crypto.randomUUID()` exists only in secure contexts (HTTPS or localhost).
 * A phone opening the dev server through the PC's LAN address
 * (`http://192.168.x.x`) is not one, so build the UUID from
 * `crypto.getRandomValues`, which works everywhere.
 */
export function uuidV4(): string {
  const bytes = new Uint8Array(16);
  crypto.getRandomValues(bytes);
  bytes[6] = (bytes[6] & 0x0f) | 0x40; // version 4
  bytes[8] = (bytes[8] & 0x3f) | 0x80; // RFC 4122 variant
  const hex = Array.from(bytes, (byte) => byte.toString(16).padStart(2, '0')).join('');
  return `${hex.slice(0, 8)}-${hex.slice(8, 12)}-${hex.slice(12, 16)}-${hex.slice(16, 20)}-${hex.slice(20)}`;
}
