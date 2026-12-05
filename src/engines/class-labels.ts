/** Mermaid stores UML member modifiers on the label group, while its generated
 * Markdown spans can explicitly reset italic to normal. Copy only that explicit
 * modifier intent to the painted runs. Presentation attributes also retain the
 * static-member underline through SVG style sanitization. */
export function restoreClassMemberModifiers(root: Element): void {
  for (const label of root.querySelectorAll<SVGGElement>(
    ".members-group > g.label,.methods-group > g.label",
  )) {
    const italic =
      (label.style.getPropertyValue("font-style") ||
        label.getAttribute("font-style")) === "italic";
    const underline = /\bunderline\b/u.test(
      label.style.getPropertyValue("text-decoration-line") ||
        label.getAttribute("text-decoration") ||
        "",
    );
    if (!italic && !underline) continue;
    for (const run of label.querySelectorAll<SVGElement>("text,tspan")) {
      const existingItalic =
        run.style.getPropertyValue("font-style") ||
        run.getAttribute("font-style");
      if (italic && (!existingItalic || existingItalic === "normal"))
        run.setAttribute("font-style", "italic");
      if (underline) {
        const own =
          run.style.getPropertyValue("text-decoration-line") ||
          run.getAttribute("text-decoration") ||
          "";
        const lines = new Set(
          own.match(/\b(?:underline|overline|line-through)\b/gu) ?? [],
        );
        lines.add("underline");
        run.setAttribute("text-decoration", [...lines].sort().join(" "));
      }
    }
  }
}

/** Native class labels use nested baseline offsets. After print typography is
 * applied those offsets can put text on a compartment rule, especially in the
 * compact profile. Center the complete name, attribute and method groups in
 * their existing compartments; the boxes, rules, connections and fonts stay
 * at their measured sizes. */
export function centerClassLabels(svg: SVGSVGElement) {
  for (const node of svg.querySelectorAll<SVGGElement>("g.node")) {
    const matrix = node.getScreenCTM();
    const outer = node.querySelector<SVGGraphicsElement>(
      ":scope > .label-container",
    );
    const rules = [
      ...node.querySelectorAll<SVGGraphicsElement>(":scope > .divider"),
    ];
    if (
      !outer ||
      rules.length !== 2 ||
      !matrix ||
      matrix.d <= 0 ||
      matrix.a <= 0 ||
      matrix.b ||
      matrix.c
    )
      continue;
    const box = outer.getBoundingClientRect();
    const limits = [
      box.top,
      ...rules
        .map((rule) => rule.getBoundingClientRect().top)
        .sort((a, b) => a - b),
      box.bottom,
    ];
    const selectors = [
      [".annotation-group", ".label-group"],
      [".members-group"],
      [".methods-group"],
    ];
    for (const [index, parts] of selectors.entries()) {
      const groups = parts.flatMap((part) => [
        ...node.querySelectorAll<SVGGElement>(`:scope > ${part}`),
      ]);
      const text = groups
        .flatMap((group) => [...group.querySelectorAll<SVGTextElement>("text")])
        .filter((label) => label.textContent?.trim());
      if (!text.length) continue;
      const painted = text.map((label) => label.getBoundingClientRect());
      const top = Math.min(...painted.map((label) => label.top));
      const bottom = Math.max(...painted.map((label) => label.bottom));
      const start = limits[index],
        end = limits[index + 1];
      if (bottom - top > end - start - matrix.d) continue;
      const shift = ((start + end) / 2 - (top + bottom) / 2) / matrix.d;
      if (Math.abs(shift) < 0.1) continue;
      for (const group of groups)
        group.setAttribute(
          "transform",
          `translate(0 ${shift}) ${group.getAttribute("transform") ?? ""}`.trim(),
        );
    }
  }
}
