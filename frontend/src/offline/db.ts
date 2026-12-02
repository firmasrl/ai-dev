import Dexie, { type EntityTable } from 'dexie';

/**
 * Local IndexedDB database (Dexie) for the offline-first client.
 *
 * Only a small key–value `meta` table exists for now. The `SyncQueue` for
 * offline completions (NFR-05) is added in build step 7 with a new
 * `this.version(2).stores({...})` call – never by editing version 1, because
 * phones that already installed the app keep their version 1 database.
 */
export interface MetaEntry {
  key: string;
  value: string;
}

export class YourMoveDb extends Dexie {
  meta!: EntityTable<MetaEntry, 'key'>;

  constructor(name = 'yourmove') {
    super(name);
    this.version(1).stores({
      meta: 'key',
    });
  }
}

export const db = new YourMoveDb();
