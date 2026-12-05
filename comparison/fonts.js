// Japanese preview faces live in the comparison page. The host bundle carries
// only the registration API and glyph probe, so a publisher can supply its own.
(() => {
  const data = globalThis.ZugumiPreviewFontData;
  const api = globalThis.Zugumi;
  if (!data || !api || typeof FontFace !== "function") return;
  const added = new Map();
  const canonicalNames = new Map(
    data.faces.map(({ family }) => [family.toLowerCase(), family]),
  );
  const canonicalName = (name) =>
    typeof name === "string"
      ? (canonicalNames.get(name.toLowerCase()) ?? name)
      : name;
  const escapeXML = (s) =>
    s.replaceAll("&", "&amp;").replaceAll("<", "&lt;").replaceAll(">", "&gt;");
  const codepoints = new Set(data.codepoints);
  const specialSequence = /[\u200d\ufe00-\ufe0f\u{e0100}-\u{e01ef}]/u;
  let currentFile,
    generation = 0;
  async function prepare() {
    const names = data.faces.map((entry) => entry.family);
    const present = new Set(await api.localFontNames(names));
    // A local() success on a phone can refer to a partial family. An entire
    // string changes width if even one character needs the differential probe.
    const repertoire = data.codepoints
      .map((p) => String.fromCodePoint(p))
      .join("");
    let measure;
    if (present.size) {
      try {
        measure = await api.browserGlyphCoverage(document);
      } catch {
        /* A verified offline subset can still render its repertoire. */
      }
    }
    await Promise.all(
      data.faces.map(async (entry) => {
        if (
          present.has(entry.family) &&
          measure &&
          (await measure(entry.family, repertoire))
        )
          return;
        try {
          const bytes = Uint8Array.from(atob(entry.woff), (c) =>
            c.charCodeAt(0),
          );
          const face = await new FontFace(entry.family, bytes).load();
          document.fonts.add(face);
          added.set(entry.family, entry);
          present.add(entry.family);
        } catch {
          // The normal unavailable/missing-glyph diagnostic remains authoritative.
        }
      }),
    );
    return added.size ? [...present] : undefined;
  }
  const ready = prepare().catch(() => undefined);
  function missingCharacters(family, text) {
    if (!added.has(canonicalName(family))) return [];
    return [...new Set(Array.from(text, (c) => c.codePointAt(0)))]
      .filter((point) => !codepoints.has(point))
      .sort((a, b) => a - b);
  }
  async function checkGlyphs(family, text) {
    if (added.has(canonicalName(family))) {
      return (
        !specialSequence.test(text) && !missingCharacters(family, text).length
      );
    }
    const measure = await api.browserGlyphCoverage(document);
    return measure(family, text);
  }
  function usedFamilies(root, families) {
    const used = new Set();
    for (const el of root.querySelectorAll("text, tspan, textPath")) {
      if (
        ![...el.childNodes].some(
          (n) => n.nodeType === Node.TEXT_NODE && n.textContent.trim(),
        )
      )
        continue;
      const family = el
        .closest("[font-family]")
        ?.getAttribute("font-family")
        ?.replace(/^["']|["']$/g, "");
      const role = el.closest("[data-zg-role]")?.getAttribute("data-zg-role");
      const name = family || families[role] || families.node;
      if (name) used.add(canonicalName(name));
    }
    return used;
  }
  function familyName(name) {
    return currentFile && name === currentFile.registration.family
      ? currentFile.name
      : name;
  }
  function exportFonts(root, families) {
    const used = [...usedFamilies(root, families)];
    const embedded = used.filter(
      (name) =>
        added.has(name) ||
        (currentFile?.embed && name === currentFile.registration.family),
    );
    return { embedded, local: used.filter((name) => !embedded.includes(name)) };
  }
  function fileBase64(file) {
    if (file.base64 === undefined) {
      const chars = [];
      for (let start = 0; start < file.bytes.length; start += 24576)
        chars.push(
          btoa(
            String.fromCharCode(...file.bytes.subarray(start, start + 24576)),
          ),
        );
      file.base64 = chars.join("");
    }
    return file.base64;
  }
  function standalone(original, families, root, inventory, forDisplay = false) {
    const parse = () =>
      new DOMParser().parseFromString(original, "image/svg+xml")
        .documentElement;
    const usedRoot = root ?? parse();
    const used = inventory ?? exportFonts(usedRoot, families);
    const selected = [...used.embedded];
    const alias = currentFile?.registration.family;
    const usesFile =
      alias && (selected.includes(alias) || used.local.includes(alias));
    if (forDisplay && usesFile && !selected.includes(alias))
      selected.push(alias);
    let externalName = currentFile?.name;
    let reference = "";
    if (usesFile) {
      const nameClash = [...selected, ...used.local].some(
        (n) => n !== alias && n.toLowerCase() === externalName.toLowerCase(),
      );
      if (nameClash) {
        if (!selected.includes(alias))
          reference = `@font-face{font-family:"${alias}";src:local("${externalName}")}`;
        externalName = alias;
      } else {
        // Only rewrite font attributes. Diagram labels can contain any text.
        const copy = parse();
        for (const el of [copy, ...copy.querySelectorAll("[font-family]")]) {
          if (
            el.getAttribute("font-family")?.replace(/^["']|["']$/g, "") ===
            alias
          )
            el.setAttribute("font-family", JSON.stringify(externalName));
        }
        original = new XMLSerializer().serializeToString(copy);
      }
    }
    if (!selected.length && !reference) return original;
    const rules = selected
      .sort()
      .map((name) =>
        name === alias
          ? `@font-face{font-family:"${externalName}";src:url(data:font/${({ truetype: "ttf", opentype: "otf" })[currentFile.format] ?? currentFile.format};base64,${fileBase64(currentFile)}) format("${currentFile.format}");font-weight:normal;font-style:normal}`
          : `@font-face{font-family:"${name}";src:url(data:font/woff;base64,${added.get(name).woff}) format("woff");font-weight:normal;font-style:normal}`,
      );
    const notices = [];
    if (selected.some((name) => added.has(name))) notices.push(data.license);
    if (alias && selected.includes(alias) && currentFile.license)
      notices.push(currentFile.license);
    const license = notices.length
      ? `<metadata>${escapeXML(notices.join("\n"))}</metadata>`
      : "";
    const at = original.indexOf(">") + 1;
    return (
      original.slice(0, at) +
      license +
      "<style>" +
      rules.join("\n") +
      reference +
      "</style>" +
      original.slice(at)
    );
  }
  const formats = new Map([
    ["wOFF", "woff"],
    ["wOF2", "woff2"],
    ["OTTO", "opentype"],
    ["\x00\x01\x00\x00", "truetype"],
    ["true", "truetype"],
  ]);
  // Read only the requested table. This avoids retaining the uncompressed
  // outlines of an entire CJK font just to discover its family name.
  async function unpackName(bytes, method, start, length) {
    if (
      !length ||
      length > 1048576 ||
      typeof DecompressionStream !== "function"
    )
      return;
    const reader = new Blob([bytes])
      .stream()
      .pipeThrough(new DecompressionStream(method))
      .getReader();
    const output = new Uint8Array(length);
    let offset = 0;
    try {
      while (offset < start + length) {
        const { done, value } = await reader.read();
        if (done) return;
        const end = offset + value.length;
        const begin = Math.max(start, offset),
          stop = Math.min(start + length, end);
        if (begin < stop)
          output.set(
            value.subarray(begin - offset, stop - offset),
            begin - start,
          );
        offset = end;
      }
      return output;
    } finally {
      await reader.cancel();
    }
  }
  function sfntNameTable(bytes, format, file) {
    const woff = format === "woff";
    for (let i = 0, count = file.getUint16(woff ? 12 : 4); i < count; i++) {
      const at = (woff ? 44 : 12) + i * (woff ? 20 : 16);
      if (file.getUint32(at) !== 0x6e616d65) continue; // 'name'
      const start = file.getUint32(at + (woff ? 4 : 8)),
        length = file.getUint32(at + (woff ? 8 : 12));
      const unpacked = woff ? file.getUint32(at + 12) : length;
      if (unpacked > 1048576 || start + length > bytes.length) return;
      const table = bytes.subarray(start, start + length);
      return length === unpacked
        ? table
        : unpackName(table, "deflate", 0, unpacked);
    }
  }
  // WOFF2 section 4.1. The name table is stored verbatim in the shared Brotli
  // stream; locating it does not require reconstructing transformed outlines.
  function woff2NameTable(bytes, file) {
    if (file.getUint32(4) === 0x74746366) return; // Font collection.
    let p = 48,
      offset = 0,
      start = 0,
      length = 0;
    function base128() {
      let value = 0;
      for (let i = 0; i < 5; i++) {
        const byte = file.getUint8(p++);
        if ((!i && byte === 0x80) || value > 0x1ffffff) throw new RangeError();
        value = value * 128 + (byte & 127);
        if (byte < 128) return value;
      }
      throw new RangeError();
    }
    for (let i = 0, count = file.getUint16(12); i < count; i++) {
      const flags = file.getUint8(p++),
        version = flags >> 6;
      let tag = flags & 63;
      if (tag === 63) {
        const literal = file.getUint32(p);
        p += 4;
        tag = { 1851878757: 5, 1735162214: 10, 1819239265: 11 }[literal] ?? 63;
      }
      const original = base128();
      const changed = tag === 10 || tag === 11 ? version !== 3 : version !== 0;
      const stored = changed ? base128() : original;
      if (tag === 5 && !changed) {
        start = offset;
        length = stored;
      }
      offset += stored;
    }
    const size = file.getUint32(20);
    if (p + size > bytes.length) return;
    return unpackName(bytes.subarray(p, p + size), "brotli", start, length);
  }
  async function internalFamily(bytes, format) {
    try {
      const file = new DataView(
        bytes.buffer,
        bytes.byteOffset,
        bytes.byteLength,
      );
      const table = await (format === "woff2"
        ? woff2NameTable(bytes, file)
        : sfntNameTable(bytes, format, file));
      if (!table) return;
      const names = new DataView(
        table.buffer,
        table.byteOffset,
        table.byteLength,
      );
      const strings = names.getUint16(4),
        records = names.getUint16(2);
      let winner,
        best = 0;
      for (let n = 0; n < records; n++) {
        const offset = 6 + n * 12,
          platform = names.getUint16(offset),
          id = names.getUint16(offset + 6);
        if (![0, 3].includes(platform) || ![1, 16].includes(id)) continue;
        const language = names.getUint16(offset + 4);
        const score =
          (id === 16 ? 4 : 1) +
          (language === 0x409 || language === 0x411 ? 1 : 0);
        if (score <= best) continue;
        const len = names.getUint16(offset + 8),
          begin = strings + names.getUint16(offset + 10);
        if (begin + len > table.length) continue;
        const name = new TextDecoder("utf-16be", { fatal: true })
          .decode(table.subarray(begin, begin + len))
          .trim();
        if (/^[\p{L}\p{M}\p{N} ._-]+$/u.test(name)) {
          winner = name;
          best = score;
        }
      }
      return winner;
    } catch {
      /* An explicit family still works when the browser lacks a decoder. */
    }
  }
  async function openFile(file, family, expectedHash) {
    const token = ++generation;
    const bytes = new Uint8Array(await file.arrayBuffer());
    const format = formats.get(String.fromCharCode(...bytes.subarray(0, 4)));
    if (!format)
      throw new Error(
        "TTF、OTF、WOFF、WOFF2の単独書体ファイルを選んでください。",
      );
    const digest = globalThis.crypto?.subtle
      ? await crypto.subtle.digest("SHA-256", bytes)
      : null;
    const hash = digest
      ? Array.from(new Uint8Array(digest), (b) =>
          b.toString(16).padStart(2, "0"),
        ).join("")
      : undefined;
    if (expectedHash && hash !== expectedHash)
      throw new Error(
        "比較条件で使った書体とファイル内容が異なります。同じ書体ファイルを選んでください。",
      );
    const known =
      data.uploadExample?.sha256 === hash && hash
        ? data.uploadExample
        : undefined;
    // A file can have the same family as a bundled face. Only the selected
    // file is measured under this private name; theme mode stays independent.
    const name =
      family?.trim() || known?.family || (await internalFamily(bytes, format));
    if (!name) {
      const problem = new Error(
        "書体名を自動取得できませんでした。正式な書体名を入力してください。",
      );
      problem.name = "FontNameRequired";
      throw problem;
    }
    if (
      !name ||
      !/[\p{L}\p{N}]/u.test(name) ||
      !/^[\p{L}\p{M}\p{N} ._-]+$/u.test(name)
    )
      throw new Error(
        "書体名を入力してください。日本語、英数字、空白、ピリオド、ハイフン、下線を使えます。",
      );
    const registration = await api.registerDiagramFont({
      family: `Zugumi User Face ${token}`,
      data: bytes,
    });
    if (token !== generation) {
      registration.dispose();
      throw new Error("あとから選んだ書体の読み込みを優先しました。");
    }
    currentFile?.registration.dispose();
    currentFile = {
      registration,
      bytes,
      name,
      hash,
      format,
      license: known?.license,
      embed: false,
    };
    return { family: name, choice: "file" };
  }
  async function options(theme, choice = "theme") {
    const bundled = await ready;
    let family;
    if (choice === "sans") family = "Noto Sans CJK JP";
    else if (choice === "serif") family = "Noto Serif CJK JP";
    else if (choice === "file") {
      if (!currentFile)
        throw new Error("使用する書体ファイルを選んでください。");
      family = currentFile.registration.family;
    } else if (choice !== "theme")
      throw new Error("図の書体を選んでください。");
    return {
      theme: family
        ? {
            ...theme,
            fonts: { node: [family], edge: [family], group: [family] },
          }
        : theme,
      additionalFonts:
        choice === "file" ? [...(bundled ?? []), family] : bundled,
      checkGlyphs,
    };
  }
  globalThis.ZugumiPreviewFonts = {
    ready,
    standalone,
    exportFonts,
    missingCharacters,
    checkGlyphs,
    options,
    openFile,
    cancelFileLoad() {
      generation++;
    },
    familyName,
    displaySvg(svg, families, root) {
      return standalone(svg, families, root, undefined, true);
    },
    setFileEmbedding(value) {
      if (currentFile) currentFile.embed = value === true;
    },
    get fileFamily() {
      return currentFile?.name;
    },
    get fileHash() {
      return currentFile?.hash;
    },
  };
})();
