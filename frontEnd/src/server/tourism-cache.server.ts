export type CacheEntry<T> = {
  expiresAt: number;
  value: T;
};

export type CacheStore = {
  get<T>(key: string): T | undefined;
  set<T>(key: string, value: T, ttlMs: number): void;
  getOrSet<T>(key: string, ttlMs: number, loader: () => Promise<T>): Promise<T>;
};

class MemoryCacheStore implements CacheStore {
  private entries = new Map<string, CacheEntry<unknown>>();

  get<T>(key: string): T | undefined {
    const entry = this.entries.get(key);
    if (!entry) return undefined;
    if (entry.expiresAt < Date.now()) {
      this.entries.delete(key);
      return undefined;
    }
    return entry.value as T;
  }

  set<T>(key: string, value: T, ttlMs: number) {
    this.entries.set(key, { value, expiresAt: Date.now() + ttlMs });
  }

  async getOrSet<T>(key: string, ttlMs: number, loader: () => Promise<T>) {
    const cached = this.get<T>(key);
    if (cached !== undefined) return cached;
    const value = await loader();
    this.set(key, value, ttlMs);
    return value;
  }
}

export const cacheTtl = {
  destinations: 24 * 60 * 60 * 1000,
  restaurants: 6 * 60 * 60 * 1000,
  hotels: 6 * 60 * 60 * 1000,
  events: 60 * 60 * 1000,
  details: 24 * 60 * 60 * 1000,
  weather: 15 * 60 * 1000,
};

export const tourismCache: CacheStore = new MemoryCacheStore();
