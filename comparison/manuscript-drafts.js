// Drafts belong to this browser history entry. Opening the same URL as a new
// document must open the named sample, even when an earlier tab has edited it.
globalThis.ZugumiManuscriptDrafts = (() => {
  const edited = new Map();
  let entry = history.state?.zugumiDraftEntry;
  const unsaved = new Set();
  function prefix() {
    if (!entry) {
      const id = Array.from(crypto.getRandomValues(new Uint32Array(4))).join(
        "-",
      );
      history.replaceState({ ...history.state, zugumiDraftEntry: id }, "");
      entry = id;
    }
    return "zugumi.drafts.1." + entry + ".";
  }
  function read(key) {
    if (!entry) return null;
    try {
      return sessionStorage.getItem(prefix() + key);
    } catch {
      return null;
    }
  }
  function write(key, value) {
    try {
      const path = prefix() + key;
      if (value === null) sessionStorage.removeItem(path);
      else sessionStorage.setItem(path, value);
      return true;
    } catch {
      return false;
    }
  }
  function restore(sample) {
    if (edited.has(sample.id)) return edited.get(sample.id);
    const raw = read("source." + sample.id);
    if (raw) {
      try {
        const record = JSON.parse(raw);
        if (
          record.original === sample.source &&
          typeof record.applied === "string" &&
          typeof record.draft === "string" &&
          record.applied.length <= 16384
        ) {
          edited.set(sample.id, record);
          return record;
        }
      } catch {
        // A malformed record cannot replace the author's manuscript.
      }
    }
    return { applied: sample.source, draft: sample.source };
  }
  function store(sample, applied, draft) {
    const prior = edited.get(sample.id);
    if (
      prior?.applied === applied &&
      prior.draft === draft &&
      !unsaved.has(sample.id)
    )
      return true;
    const key = "source." + sample.id;
    let serialized = null;
    if (applied === sample.source && draft === sample.source) {
      if (!edited.delete(sample.id) && !unsaved.has(sample.id)) return true;
    } else {
      const record = { original: sample.source, applied, draft };
      edited.set(sample.id, record);
      serialized = JSON.stringify(record);
    }
    const saved = write(key, serialized);
    if (saved) unsaved.delete(sample.id);
    else unsaved.add(sample.id);
    return saved;
  }
  return {
    restore,
    store,
    get settings() {
      return read("settings");
    },
    saveSettings(serialized) {
      return write("settings", serialized);
    },
    get selection() {
      return read("selection");
    },
    select(id) {
      if (read("selection") !== id) write("selection", id);
    },
  };
})();
